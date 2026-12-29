# 学术 CV 写作 Skill

给申请研究型硕士、博士、奖学金和联系导师的人用。它先判断你属于哪种情况，告诉你要准备什么、每栏写多少字，再一个一个提问，最后写成中英文两版学术 CV，导出 Word 和 PDF。没发过论文也能用。

![样例：中文版和英文版](examples/preview.png)

## 它做什么

1. **定情况**：没有论文、有论文、工作后再申请，三种情况的写法和顺序不一样。
2. **给清单**：列出每栏必须有什么、写几条、写多少字，标出你已经有的和还缺的。
3. **逐个问**：一次一个问题，最多 10 个。用大白话回答，忘了就说忘了。
4. **写和查**：没说过的不写，缺的标黄。自动检查字数、过长的条目、空话套话、漏翻，以及中英文数字对不对得上。
5. **交付**：中英文各一份 Word 和 PDF，黑白排版，文件名带姓名。

## 每栏写多少

| 栏目 | 必须有 | 几段、几条 | 中文 | 英文 |
| --- | --- | --- | --- | --- |
| 研究兴趣 | 方向，加上具体的问题或方法 | 3～6 个短语 | 20～90 字 | 10～60 词 |
| 教育背景 | 学校、学位、时间、成绩和满分、论文题目 | 每段 2～4 条 | 每段 20～160 字 | 每段 10～110 词 |
| 研究经历 | 问题、方法、自己做的部分、结果 | 2～4 段，每段 3～4 条 | 每段 60～200 字 | 每段 40～130 词 |
| 课程项目 | 方法和结果 | 0～2 段，每段 1～2 条 | 每段 25～100 字 | 每段 15～65 词 |
| 工作经历 | 只写和研究有关的部分 | 1～3 段，每段 1～3 条 | 每段 30～130 字 | 每段 20～85 词 |
| 技能 | 工具，加上用来做过什么 | 3～5 行 | 共 20～160 字 | 共 10～100 词 |

论文、会议报告、教学、奖项和推荐人的要求见[完整说明](skills/academic-cv/references/sections.md)。字数是按 1～2 页的篇幅倒推的参考值，目标学校另有要求时以学校为准。

## 安装到豆包工作

打开豆包电脑版，切换成「工作」，发送：

> 帮我安装这个技能：https://github.com/dujunyi416/academic-cv-skill

也可以下载[安装包](downloads/academic-cv.zip)，解压后从技能入口导入。

## 使用

有旧简历、成绩单或论文就一起上传，没有也行：

> 用 academic-cv 帮我写学术 CV，我想申请环境科学的研究型硕士。

只想检查现有的 CV：

> 用 academic-cv 检查我上传的 CV，先列问题，不要改。

## 样例

三份样例里的人、学校、公司和论文都是虚构的。

| 情况 | 样例 |
| --- | --- |
| 没有论文，本科在读 | [林一，环境科学](examples/A-没有论文) |
| 有论文，硕士在读 | [周然，公共卫生](examples/B-有论文) |
| 工作五年后申请 | [许言，交通工程](examples/C-工作后申请) |

## 版式和规则的依据

- [哈佛大学文理研究生院 CV 指南（2025）](https://careerservices.fas.harvard.edu/resources/gsas-cv-cover-letter-guide/)：字体字号、边距、日期靠右、倒序、动词短语、不写人称
- [加州大学伯克利分校就业中心](https://career.berkeley.edu/grad-students-postdocs/academic-job-search/the-cv-part-2-elements/)：论文状态的写法、第二页起写姓名和页码、奖项说明评选范围
- [达特茅斯学院 CV 指南](https://careerdesign.dartmouth.edu/resources/curriculum-vitae/)：研究兴趣的数量、教育背景和研究经历要写什么、文件名带姓名
- [科罗拉多大学博尔德分校](https://www.colorado.edu/graduateschool/services-resources/career-resources/how-write-cv)：研究经历不要求发表，写清背景、分工和结果
- [伯明翰大学申博 CV 指南](https://intranet.birmingham.ac.uk/student/careers/postgraduate/further-study/quick-guide-cv-for-a-phd-application.aspx)：没有论文就去掉该栏，重点写论文项目和研究技能

## 文件

```
skills/academic-cv/
  SKILL.md                 工作流程
  references/sections.md   每栏写什么、写多少、按什么顺序
  references/interview.md  三种情况的提问清单
  references/wording.md    用词、动词、论文状态、中英文对应
  scripts/build_cv.py      检查和排版，需要 Python 和 python-docx
  assets/example-*.json    三种情况的样例数据
```

## 使用前知道

- 它不会替你编经历。发出前请自己核对事实，删干净标黄的待补。
- 上传的材料会交给你使用的 AI 产品处理，身份证号、住址这类信息不用提供。
