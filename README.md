# python-engineering

FastAPI 学习与练习用仓库。前半段是跟着课程敲的各类参数练习，后半段把之前 `rag-demo` 里的知识库问答搬到了接口上，加了一个能在浏览器里直接对话的页面。

## 运行

环境：Python 3.11，依赖 `fastapi[standard]`、`requests`、`python-dotenv`。

1. 在项目根目录建 `.env`，写一行：

   ```
   DEEPSEEK_API_KEY=你的密钥
   ```

   `.env` 在 `.gitignore` 里，不会被提交。

2. 在虚拟环境里启动：

   ```
   uvicorn main:app --reload
   ```

3. 浏览器打开 `http://127.0.0.1:8000/chat` 就能对话；接口文档在 `/docs`。

注意：服务要在项目根目录启动，因为 `knowledge.txt` 是按相对路径读取的；改了 `.env` 必须手动重启服务，`--reload` 只监视 `.py` 文件。

## 文件

- `main.py`：全部路由和页面都在这一个文件里。
- `knowledge.txt`：知识库，每行一条，格式是「标签 空格 内容」，标签用于字面匹配问题。
- `.gitignore`：忽略虚拟环境、`__pycache__`、`.env`。

## 接口

| 方法 | 路径 | 说明 | 参数位置 |
|---|---|---|---|
| GET | `/` | 返回 Hello World | 无 |
| GET | `/hello/{name}` | 路径参数示例 | 路径 |
| GET | `/Hi/{name}` | 路径参数示例 | 路径 |
| GET | `/books/{id}` | 按编号取书，`id` 限制 1-4 | 路径 + `Path` 校验 |
| GET | `/news/new_lists` | 分页示例，`skip` 小于 100，默认 0/10 | 查询 + `Query` |
| POST | `/register` | 请求体示例，用户名 2-10 字、密码 6-15 字 | JSON 体 + `Field` |
| POST | `/ask` | 问答接口，带知识库检索和多轮上下文 | JSON 体 |
| GET | `/chat` | 对话页面（HTML） | 无 |

`/docs` 是 FastAPI 自动生成的接口文档，每个接口的参数约束、必填项、说明都在里面，调接口不用手写测试代码。

## `/ask` 的用法

请求体：

```json
{
  "question": "内部项目代号是什么",
  "history": []
}
```

- `question`：必填，1-200 字。
- `history`：可选，之前的对话记录，每项是 `{"role": "user" 或 "assistant", "content": "..."}`，不传默认空列表。类型不对返回 422。

响应：

```json
{
  "answer": "内部项目代号是：蓝隼-7。",
  "history": [
    {"role": "user", "content": "内部项目代号是什么"},
    {"role": "assistant", "content": "内部项目代号是：蓝隼-7。"}
  ]
}
```

处理流程：

1. 遍历 `knowledge.txt` 的每一行，取第一个空格前的标签，如果标签出现在 `question` 里就把这行收进 `matched_lines`。
2. 命中则把命中行用换行拼起来放在问题前面，作为发给模型的内容；没命中就只发问题本身（不额外提示）。
3. 拼出发给 DeepSeek 的 `messages`：`history` 加上本轮的用户消息。
4. 用 `requests.post` 调 DeepSeek 的 `chat/completions`，非 200 时抛 502，错误信息里带上游状态码。
5. 把模型回答追加成一条 `assistant` 消息，作为新的 `history` 一起返回。

## 多轮上下文是怎么做的

服务端**不保存任何对话状态**，历史全靠调用方保管：

- 第一次请求不传 `history`（或传空数组），服务端按一问一答处理，返回的 `history` 里有本轮的两条消息。
- 下一次请求把上次返回的 `history` 原样带上，服务端在它后面拼上新的问题，一起发给模型，所以模型能看到前面说过什么。
- 前端页面里用 `conversationHistory` 这个变量存这份历史，每轮拿响应里的 `history` 整个替换掉。

这样设计的好处是服务重启不丢历史、不用处理多用户并发和清理；代价是请求体随轮数变长，而且服务端信任调用方传来的 `history` 内容（只校验类型，不校验里面写了什么），目前是自用小项目，暂时不处理。

## `/chat` 页面

`/chat` 返回一段 HTML，包含输入框、提问按钮和回答区。页面里的脚本做三件事：点按钮时用 `fetch` 向 `/ask` 发 POST，请求体带上输入框内容和 `conversationHistory`；拿到响应后把「问：… 答：…」追加到回答区；把响应里的 `history` 存下来供下一轮用。

回答区用 `textContent` 写入而不是 `innerHTML`，避免模型返回的内容被当 HTML 执行；容器设了 `white-space: pre-wrap`，换行才会真的显示成换行。

页面里写 JS 的换行转义要写 `\\n`：这段 HTML 是放在 Python 三引号字符串里返回的，写成 `\n` 会被 Python 先变成真换行符，浏览器收到一个没闭合的 JS 字符串，整个脚本报语法错误、一行都不执行。

## 已知局限

- 检索是标签字面匹配：问题里必须出现「内部项目代号」这样的标签才会命中，换个说法（「代号是什么」）就查不到。
- 每次请求都在等模型返回，接口没有设超时，模型慢的时候页面会一直等。
- 页面上的回答原样显示模型返回的文本，Markdown 的 `**` 粗体标记会直接露出来；空输入点提问会显示 `undefined`。
- `/books/{id}` 和 `/news/new_lists` 返回的是集合（`{f"..."}` 写法），形状是 JSON 数组，是跟着课程写的练习，没有改。
- `main.py` 里所有路由都在一个文件，练习够用，项目变大后需要拆分。

## 提交习惯

commit message 写做了什么事，比如「请求体参数_Field类型注解practice」「FastAPI接入rag项目2」。
