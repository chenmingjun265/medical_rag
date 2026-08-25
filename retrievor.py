#这个文件的整体定位是外网联网检索 + 检索结果排序工具模块
#rag.py 中启用「联网搜索」开关时，直接调用这个方法获取外网补充资料。
#作用就是：当你的本地知识库资料不足时，自动爬取必应网页，
#然后提供两种排序算法（关键词匹配 / 语义向量匹配），
#清洗、筛选出高质量网页文本给大模型做补充背景资料。
#整体分为两大块：
#独立函数 search_bing()：爬取必应搜索结果网页
#TextRecallRank 类：对爬取到的网页做分段、打分、筛选、排序
#最后全局导出 q_searching，rag.py 直接调用这个函数实现联网补充资料。
import requests        # 发送http请求，爬网页核心库
import json            # 处理json数据（项目向量/元数据用）
import re              # 正则表达式，清洗多余空白字符
from lxml import etree # 网页html解析器，提取标题、正文
import chardet         # 自动识别网页编码，解决中文乱码
import jieba.analyse   # 中文分词、提取关键词（关键词召回模式依赖）
from text2vec import * # 导入向量化工具：get_vector、get_sim 向量相似度计算
from config import Config # 读取全局配置topd/topt/recall_way等参数

def search_bing(query):
    """利用newbing搜索接口，用于检索与query相关的背景信息，作为检索内容
    input：query
    output：{'url':'','text':'','title':''}
    """
    headers = {
        'Cookie': os.getenv('BING_COOKIE', ''),
        # Cookie：登录态凭证，带cookie爬更容易拿到完整中文搜索结果，无cookie容易返回验证码 / 英文页面
        'Accept-Encoding': 'gzip, deflate',
        'Accept-Language': 'zh-CN,zh;q=0.9',
        # Accept - Language：强制请求中文内容
        'Accept': '*/*',
        'Referer': 'https://cn.bing.com/search?',
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/117.0.0.0 Safari/537.36'
        # User - Agent：伪装成Chrome浏览器，否则必应会拦截爬虫，返回403拒绝访问
        }

    # 拼接用户搜索词，GET 访问必应搜索页，拿到搜索结果 HTML 源码。
    res = []
    url = 'https://cn.bing.com/search?q=' + query + '&qs=n&form=QBRE'
    r = requests.get(url, headers=headers)

    #网页编码不固定（gbk/utf8），chardet 自动检测；解析成 etree dom 对象，方便 xpath 提取内容
    try:
        encoding = chardet.detect(r.content)['encoding']
        r.encoding = encoding
        dom = etree.HTML(r.content.decode(encoding))
    except:
        dom = etree.HTML(r.content)


    url_list = []
    tmp_url = []
    #只采集列表的第一页
    for sel in dom.xpath('//ol[@id="b_results"]/li/h2'):
        l = ''.join(sel.xpath('a/@href'))
        title = ''.join(sel.xpath('a//text()')).split('-')[0].strip()
        if 'http' in l and l not in tmp_url and 'doc.' not in l:
            url_list.append([l,title])
            tmp_url.append(l)

    #此处是为了循环打开每个子网页提取正文
    #timeout=(5,5)：连接 5 秒、读取 5 秒超时，防止卡死
    #//p/text()：提取网页所有<p>段落文字，拼接成完整正文
    #过滤：正文长度 > 15 字符才保留，过滤空页面、广告页面
    #异常捕获：网页打不开、404、证书错误直接跳过，不中断整个爬虫流程
    for turl,title in url_list:
        try:
            tr = requests.get(turl, headers=headers, timeout=(5, 5))
            tdom = etree.HTML(tr.content.decode('utf-8'))
            text = '\n'.join(tdom.xpath('//p/text()'))
            if len(text) > 15:
                tmp = {}
                tmp['url'] = turl
                tmp['text'] = text
                tmp['title'] = title
                res.append(tmp)
        except Exception as e:
            print(e)
            pass
    return res
    #return res 结构化网页数据，交给下方 TextRecallRank 做排序筛选
class TextRecallRank():
    """
    实现对检索内容的召回与排序
    """

    def __init__(self,cfg):
        self.topk = cfg.topk  # jieba，结巴分词提取关键词最大数量
        self.topd = cfg.topd  # 第一轮筛选保留topd个网页标题
        self.topt = cfg.topt  # 最终输出topt个高质量文本片段
        self.maxlen = cfg.maxlen  # 单个文本片段最大字符长度
        self.recall_way = cfg.recall_way  # 召回模式 keyword / embed


#从94到185行都是按照关键词找回的基本流程，之后的186~260+是按照向量相似度进行召回的流程
    def query_analyze(self,query):
        """query的解析，目前利用jieba进行关键词提取
        input:query,topk
        output:
            keywords:{'word':[]}
            total_weight: float number
        """
        #jieba.extract_tags：提取问句核心词汇，withWeight=True 附带权重（词汇重要程度）
        #示例 query=2 型糖尿病用药，关键词：[("糖尿病",1.2),("用药",0.9)]
        #total_weight 权重归一化系数，用于后续打分均衡。
        keywords = jieba.analyse.extract_tags(query, topK=self.topk, withWeight=True)
        total_weight = self.topk / sum([r[1] for r in keywords])
        return keywords,total_weight

    def text_segmentate(self, text, maxlen, seps='\n', strips=None):
        """这个是将文本按照标点符号划分为若干个短句
        递归分段工具，通用函数，两种召回模式都会调用
        功能：长网页文本按分隔符切割，控制单段长度不超过 maxlen（128）
        切割顺序：优先换行\n，再用句号。切割，保证句子不被拦腰截断；
        递归逻辑：拼接后超过长度就递归拆分，输出短句列表。
        """
        text = text.strip().strip(strips)
        if seps and len(text) > maxlen:
            pieces = text.split(seps[0])
            text, texts = '', []
            for i, p in enumerate(pieces):
                if text and p and len(text) + len(p) > maxlen - 1:
                    texts.extend(self.text_segmentate(text, maxlen, seps[1:], strips))
                    text = ''
                if i + 1 == len(pieces):
                    text = text + p
                else:
                    text = text + p + seps[0]
            if text:
                texts.extend(self.text_segmentate(text, maxlen, seps[1:], strips))
            return texts
        else:
            return [text]


#以下两个类是给标题和正文进行打分，打分逻辑越匹配关键词分数越高，后续按分数倒序排序，只取高分片段。
    def recall_title_score(self,title,keywords,total_weight):
        """标题打分：关键词出现在标题则累加权重计算query与标题的匹配度。"""
        score = 0
        for item in keywords:
            kw, weight =  item
            if kw in title:
                score += round(weight * total_weight,4)
        return score
    
    def recall_text_score(self, text, keywords, total_weight):
        """段落打分：关键词在段落出现就加分（不统计出现次数）计算query与text的匹配程度。"""
        score = 0
        for item in keywords:
            kw, weight = item
            p11 = re.compile('%s' % kw)
            pr = p11.findall(text)
            # score += round(weight * total_weight, 4) * len(pr)
            score += round(weight * total_weight, 4) 
        return score


    #下边这个类是通过关键词进行召回的完整流程
    def rank_text_by_keywords(self,query,data):

        #提取问句关键词
        keywords,total_weight = self.query_analyze(query)
        
        #先召回title，遍历所有网页，给标题打分，取topd高分网页
        title_score = {}
        for line in data:
            title = line['title']
            title_score[title] = self.recall_title_score(title,keywords,total_weight)
        title_score = sorted(title_score.items(),key=lambda x:x[1],reverse=True)
        # print(title_score)
        recall_title_list = [t[0] for t in title_score[:self.topd]]
        
        #召回sentence，筛选保留高分网页，把网页正文拆分成短句
        sentence_score = {}
        for line in data:
            title = line['title']
            text = line['text']
            if title  in recall_title_list:
                for ct in self.text_segmentate(text,self.maxlen, seps='\n。'):
                    ct = re.sub('\s+', ' ', ct)
                    if len(ct)>=20:
                        sentence_score[ct] = self.recall_text_score(ct,keywords,total_weight)
        #把召回的段落按照分数进行降序排序，取前topt拼接返回
        sentence_score = sorted(sentence_score.items(),key=lambda x:x[1],reverse=True)
        recall_sentence_list = [s[0] for s in sentence_score[:self.topt]]
        return '\n'.join(recall_sentence_list)
#向量语义召回（项目默认模式）
    def rank_text_by_text2vec(self, query, data):
        """通过text2vec召回"""
        #函数健壮性考虑
        if not data:
            print("Warning: No data provided for ranking")
            return ""

        # 构建列表：[用户问题, 网页标题1, 网页标题2...]这也是召回标题的标准
        title_list = [query]
        for line in data:
            title = line['title']
            title_list.append(title)
        
        # 确保至少有两个标题，否则无法进行相似度计算，函数健壮性考虑
        if len(title_list) <= 1:
            print("Warning: Not enough titles for similarity calculation")
            return ""
        #调用text2vec批量向量化的步骤1/2，计算余弦相似度
        title_vectors = get_vector(title_list, 8)
        
        # 检查向量化是否成功，函数健壮性考虑
        if title_vectors.numel() == 0 or title_vectors.size(0) <= 1:
            print("Warning: Title vectorization failed or returned insufficient vectors")
            return ""
        #调用text2vec批量向量化的步骤2/2，计算余弦相似度
        title_score = get_sim(title_vectors)#这边调用了text2vec的模型，get_sim
        
        # 检查相似度计算是否成功，函数健壮性考虑
        if not title_score:
            print("Warning: Title similarity calculation failed")
            return ""
        #相似度从高到低排序1/2，取topd标题对应的网页
        title_score = dict(zip(title_score, range(1, len(title_list))))
        title_score = sorted(title_score.items(), key=lambda x:x[0], reverse=True)
        
        # 确保有足够的标题用于召回，健壮性考虑
        if not title_score or self.topd <= 0:
            print("Warning: No title scores or invalid topd parameter")
            return ""

       #相似度从高到低排序2/2，取topd标题对应的网页
        recall_title_list = [title_list[t[1]] for t in title_score[:min(self.topd, len(title_score))]]

        # 筛选网页正文、分段进行sentence的召回
        sentence_list = [query]
        for line in data:
            title = line['title']
            text = line['text']
            if title in recall_title_list:
                for ct in self.text_segmentate(text, self.maxlen, seps='\n。'):
                    ct = re.sub('\s+', ' ', ct)
                    if len(ct) >= 20:
                        sentence_list.append(ct)

        # 确保至少有两个句子，否则无法进行相似度计算，健壮性考虑
        if len(sentence_list) <= 1:
            print("Warning: Not enough sentences for similarity calculation")
            return ""
        # 段落向量化，相似度排序，输出最优片段1/4
        sentence_vectors = get_vector(sentence_list, 8)
        
        # 检查向量化是否成功
        if sentence_vectors.numel() == 0 or sentence_vectors.size(0) <= 1:
            print("Warning: Sentence vectorization failed or returned insufficient vectors")
            return ""
        # 段落向量化，相似度排序，输出最优片段2/4
        sentence_score = get_sim(sentence_vectors)
        
        # 检查相似度计算是否成功
        if not sentence_score:
            print("Warning: Sentence similarity calculation failed")
            return ""
        # 段落向量化，相似度排序，输出最优片段3/4
        sentence_score = dict(zip(sentence_score, range(1, len(sentence_list))))
        sentence_score = sorted(sentence_score.items(), key=lambda x:x[0], reverse=True)
        
        # 确保有足够的句子用于召回
        if not sentence_score or self.topt <= 0:
            print("Warning: No sentence scores or invalid topt parameter")
            return ""
        #段落向量化，相似度排序，输出最优片段4/4
        recall_sentence_list = [sentence_list[s[1]] for s in sentence_score[:min(self.topt, len(sentence_score))]]
        return '\n'.join(recall_sentence_list)

    #语义向量召回，比关键词更智能，项目默认 recall_way="embed"
    #核心逻辑：不靠字面关键词，靠语义相似度匹配
    #执行步骤：
    #1.把【用户问题 + 全部网页标题】批量转为向量
    #2.计算问题向量和所有标题向量的余弦相似度，数值越高语义越接近
    #3.筛选相似度最高topd个网页
    #4.对应网页正文分段，再次把【问题 + 所有短句】向量化计算相似度
    #5.取语义最匹配的 topt 个文本拼接输出
    #关键词 VS 向量召回直观对比
    #关键词：只匹配字面文字，搜 “降压药”，“控制血压药物” 完全匹配不到
    #向量：能识别同义语义，“降压药” 和 “控制血压药物” 相似度很高，会被筛选出来

    #query_retrieve对外统一入口（最关键对外接口）
    def query_retrieve(self,query):
        #调用爬虫拿到全网网页数据
        data = search_bing(query)
        #根据配置选择召回模式,默认是向量召回模式，也就是text2vec
        if self.recall_way == 'keyword':
            bg_text = self.rank_text_by_keywords(query,data)
        else:
            bg_text = self.rank_text_by_text2vec(query,data)
        #返回清洗排序后的全网背景文本
        return bg_text


cfg = Config()
trr = TextRecallRank(cfg)
q_searching = trr.query_retrieve
