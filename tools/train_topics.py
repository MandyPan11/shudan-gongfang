"""Refresh the optional, on-device topic recommender inside a private workbench directory.

Export examples first with node tools/training_data.cjs ../private-folder.
Training is offline. This tool does not read customer requests or train on personal edits.
"""
import argparse
import json
import re
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.svm import LinearSVC

# Short example requests teach vocabulary that is less common in published titles.
EXAMPLES = {
    'early': '老师怎样观察幼儿的游戏|幼小衔接入学准备|托班一日生活|幼儿园区域活动|园本课程|孩子入园分离焦虑|幼儿园教师备课|保教活动|中班区域游戏|学前儿童游戏|大班幼儿自主游戏|幼儿园环境创设|师幼互动',
    'teacher': '青年老师怎么上好课|教师成长和教学反思|新老师备课|怎样设计优质课|老师的职业发展|提高课堂教学能力|如何听课评课|教师专业发展|课程设计和作业设计|如何当一名好老师|课堂提问技巧',
    'class': '学生不遵守课堂纪律|老师怎样管理班级|班主任如何与学生沟通|校园欺凌预防|学生行为习惯养成|如何开展主题班会|班风建设和带班方法|班干部培养|孩子在班里打架|班级纪律|班主任工作案例',
    'leader': '学校管理制度|校长领导力|校本教研管理|学校课程建设|学校发展规划|教师队伍建设|校园文化建设|校长怎样办学|教研组长|学校治理',
    'chinese': '语文教学|作文批改|教孩子读写|识字写字教学|整本书阅读指导|怎么教古诗文|阅读理解教学|提升写作能力|语文老师备课|课堂习作',
    'math': '数学课堂|数学老师|教孩子学算术|培养数感|应用题教学|几何思维|数学解题方法|如何教分数|计算能力训练|代数教学',
    'language': '英语课|外语老师|自然拼读|英文听说|英语绘本教学|双语教学|口语教学|记单词|英语学习方法|英语阅读',
    'stem': '跨学科课程|科学课实验|物理老师备课|生物课|化学实验教学|小学科学教学|劳动课|体育老师|地理课堂|科学探究活动',
    'tech': '用大模型备课|智能工具给学生批改作业|AI赋能课堂|数字化教学工具|智能教学|生成式人工智能辅助老师|智慧教室|信息技术和教育|用电脑上课|用AI写教案|用智能助手改作业',
    'psych': '学生情绪调节|学生考试紧张|如何缓解焦虑|孩子不敢上学|学生压力和抑郁|特殊儿童融合|情绪管理|孩子社交恐惧|青少年心理辅导|帮助孩子克服恐惧|考前焦虑|情绪疏导|缓解压力|心理咨询|孩子厌学怎么办|孩子自卑|注意力缺陷|孩子总是发脾气|提高抗挫折能力',
    'family': '家长和孩子的沟通|家长如何陪孩子学习|亲子关系|父母怎么和孩子相处|青春期孩子不听话|家庭教育|家长读物|家长如何教育孩子|父母如何管教孩子|爸爸妈妈和孩子一起读|改善家庭关系|家长陪伴成长|父母和孩子沟通技巧|亲子共读',
    'kids': '给小朋友讲故事|睡前故事|儿童绘本|童话故事|儿童文学|桥梁书|孩子自主阅读|儿童小说|小朋友爱看的故事书|给学生看的课外故事|少儿读物',
    'exam': '期末复习|同步练习册|单元测试卷|中考真题|高考模拟题|刷题练习|课后习题|教辅资料|试题汇编|冲刺备考|教材全解',
    'human': '文学名著|中国历史故事|传统文化经典|散文诗歌|作家作品|经典小说|历史人物传记|世界名著|人文社科|古典文学',
    'science': '恐龙和宇宙|给孩子讲科学知识|动物植物百科|天文地理|自然科普|十万个为什么|航天探索|科学家故事|认识星球|了解海洋生物|自然博物|太空探险',
}


def train(data):
    labels = data['keys']
    assert set(labels) == set(EXAMPLES)
    texts, tags, weights = [], [], []
    seen = set()
    for name, keys in data['records']:
        text = ''.join(re.findall(r'[a-zA-Z一-龥]', name.lower()))
        if len(text) < 2 or text in seen:
            continue
        seen.add(text)
        texts.append(text)
        tags.append(keys)
        weights.append(1.0)
    for k in labels:
        for phrase in EXAMPLES[k].split('|'):
            texts.append(phrase.lower())
            tags.append([k])
            weights.append(7.0)
    vectorizer = TfidfVectorizer(analyzer='char', ngram_range=(2, 3), binary=True, min_df=1)
    x = vectorizer.fit_transform(texts)
    coeffs, bias = [], []
    for k in labels:
        model = LinearSVC(C=1.4, class_weight='balanced', dual=True, random_state=7, max_iter=5000)
        model.fit(x, [int(k in row) for row in tags], sample_weight=weights)
        coeffs.append(model.coef_[0])
        bias.append(round(float(model.intercept_[0]), 3))
    # Quantize the strongest positive and negative signals. No full titles or IDs are exported.
    vocab = vectorizer.get_feature_names_out()
    words = {}
    for i, coef in enumerate(coeffs):
        top = np.argsort(-abs(coef), kind='stable')[:650]
        for j in top:
            if abs(coef[j]) < .24:
                continue
            term = words.setdefault(vocab[j], [round(vectorizer.idf_[j], 2)])
            term.extend([i, round(float(coef[j]), 2)])
    return {'labels': labels, 'bias': bias, 'words': words}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    if args.folder.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        parser.error('Use a private unpack outside this repository')
    data = json.loads((args.folder / 'training.json').read_text())
    model = json.dumps(train(data), ensure_ascii=False, separators=(',', ':'))
    path = args.folder / 'engine.js'
    new, n = re.subn(r'^  const requestModel=.*?;$', lambda _: '  const requestModel=' + model + ';',
                     path.read_text(), flags=re.M)
    if n != 1:
        raise ValueError('Expected a single model marker')
    path.write_text(new)
    print('Updated the local suggestion model. Test with held-out requests before rebuilding.')


if __name__ == '__main__':
    main()
