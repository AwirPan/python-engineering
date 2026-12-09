# python-engineering

跟着视频补 Python 工程化时，每天写出来的、能单独运行的小文件放这里。这是练习记录，不是作品。

## 为什么单独一个仓库

`rag-demo` 是 RAG 作品，`File_project` 是代码统计工具，各自的提交历史讲各自的事。这个仓库只放工程化练习，混进去以后翻 log 分不清哪次改动属于哪件事。

## 文件怎么放

按天或按主题分文件，比如 `day01_函数拆分.py`、`requirements_练习.py`。别在一个 `test.py` 里反复删写——本地误删就找不回来，也不好复习。

## commit message

写这次做了什么，比如「拆出第一个模块」「加 requirements.txt」「写出 POST /chat 接口」。不写 `26_12_9_1` 这种日期编号，几个月后回看全是数字，想找某次改动只能一条条 `git show`。

## 环境

Python 3.11.9 + PyCharm。`.gitignore` 已排除 `.venv/`、`.idea/`、`__pycache__/`、`*.pyc`、`.env`，密钥和虚拟环境不会进仓库。

## 不提交什么

力扣 / 代码随想录的题解代码不进这里：那些题只写 `class Solution` 里的方法，平台自带测试，复制到本地跑不起来。刷题证明靠简历上的力扣个人主页链接。
