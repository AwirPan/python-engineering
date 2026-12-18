# python-engineering

FastAPI 学习与练习用仓库。把之前 `rag-demo` 里的知识库问答搬到了接口上，加了一个能在浏览器里直接对话的页面，后来又把标签字面匹配换成了向量检索。跟随课程敲的参数练习路由已清理，现在只保留两个业务接口。

## 运行

环境：Python 3.11，依赖 `fastapi[standard]`、`requests`、`python-dotenv`。向量化用硅基流动 SiliconFlow 的免费模型 `BAAI/bge-m3`，生成回答仍用 DeepSeek。

1. 在项目根目录建 `.env`，写两行（两个 key 互不通用）：

   ```
   DEEPSEEK_API_KEY=你的密钥
   SILICONFLOW_API_KEY=你的密钥
   ```

   `.env` 在 `.gitignore` 里，不会被提交。

2. 在虚拟环境里启动：

   ```
   uvicorn main:app --reload
   ```

   启动时会把 `knowledge.txt` 的 7 行各向量化一次（7 次请求），所以日志要等几秒才出现 `Application startup complete`；`--reload` 每重载一次也会重算。

3. 浏览器打开 `http://127.0.0.1:8000/chat` 就能对话；接口文档在 `/docs`。

注意：服务要在项目根目录启动，因为 `knowledge.txt` 是按相对路径读取的；改了 `.env` 必须手动重启服务，`--reload` 只监视 `.py` 文件。

## 文件

- `main.py`：两个接口、向量化函数、相似度函数、页面 HTML 都在这一个文件里。
- `knowledge.txt`：知识库，每行一条，格式是「标签 空格 内容」。标签不再是检索依据，只是让内容读起来更清楚。
- `.gitignore`：忽略虚拟环境、`__pycache__`、`.env`。

## 接口

| 方法 | 路径 | 说明 | 参数位置 |
|---|---|---|---|
| POST | `/ask` | 问答接口，带向量检索和多轮上下文 | JSON 体 |
| GET | `/chat` | 对话页面（HTML） | 无 |

`/docs` 是 FastAPI 自动生成的接口文档，参数约束、必填项、说明都在里面，调接口不用手写测试代码。测 `/ask` 时点 `Try it out`，把 Request body 整框换成 `{"question": "代号叫什么"}` 即可；自动生成的 `additionalProps` 示例占位要删掉，否则 `history` 里会混入一条没有 `role`/`content` 的消息，DeepSeek 返回 422、接口转成 502。

## `/ask` 的用法

请求体：

```json
{
  "question": "内部项目代号是什么",
  "history": []
}
```

- `question`：必填，1-200 字。
- `history`：可选，之前的对话记录，每项是 `{"role": "user" 或 "assistant", "content": "..."}`，不传默认空列表。只校验是不是字典列表，不校验字典里有没有 `role` 和 `content`。

响应：

```json
{
  "answer": "内部项目代号是：蓝隼-7。",
  "history": [
    {"role": "user", "content": "内部项目代号 蓝隼-7。\n验收编号 YS-8842。\n内部项目代号是什么"},
    {"role": "assistant", "content": "内部项目代号是：蓝隼-7。"}
  ]
}
```

处理流程：

1. `get_embedding(question)` 把问题变成 1024 维向量；服务启动时已用同样的函数把 7 行知识库各转一次，存在 `knowledge_embeddings` 里，两个列表下标对齐。
2. 用 `cosine_similarity` 逐条算问题向量与知识库向量的余弦相似度，得到 `similarity_scores`。
3. 按分数从高到低排序，取前 `top_k`（当前 2）条原文作为 `top_lines`。
4. 把这几行用换行拼成 `retrieved_context`，放在问题前面组成 `content`；再拼上 `history` 作为发给 DeepSeek 的 `messages`。
5. 用 `requests.post` 调 DeepSeek 的 `chat/completions`，非 200 时抛 502，错误信息里带上游状态码。
6. 把模型回答追加成一条 `assistant` 消息，作为新的 `history` 一起返回。

## 向量检索是怎么做的

`get_embedding(text)` 调 `https://api.siliconflow.cn/v1/embeddings`，请求体是 `{"model": "BAAI/bge-m3", "input": text}`，取 `response.json()["data"][0]["embedding"]`。DeepSeek 官方 API 不提供 embedding 端点，所以"生成"和"向量化"分给两家服务。

`cosine_similarity(vec_a, vec_b)` 用纯 Python 实现余弦相似度：点积除以两个向量模长之积，值在 -1 到 1 之间，越接近 1 说明两段文本语义越接近。返回值不是概率也不是正确率，只是两个 1024 维向量夹角的余弦。

实测分数分布（问题 → 最高分的那条知识）：

```
0.7317  内部项目代号是什么  → 内部项目代号 蓝隼-7。
0.7111  负责人是谁          → 负责人 周砚。
0.5552  代号叫什么          → 内部项目代号 蓝隼-7。
--- 0.5 ---
0.4914  南京有什么好吃的    → 办公地点 南京市鼓楼区。
0.4462  今天天气真好        → 负责人 周砚。
0.3798  1+1等于几           → 测试环境 内网 A 区 3 号机。
```

「代号叫什么」不含「内部项目代号」这个标签，字面匹配必然零命中，但向量分数仍有 0.5552，这就是换成语义检索的价值。0.5 附近能把相关问题与无关问题分开，但当前代码还没加这个门槛。

## 多轮上下文是怎么做的

服务端**不保存任何对话状态**，历史全靠调用方保管：

- 第一次请求不传 `history`（或传空数组），服务端按一问一答处理，返回的 `history` 里有本轮的两条消息。
- 下一次请求把上次返回的 `history` 原样带上，服务端在它后面拼上新的问题，一起发给模型，所以模型能看到前面说过什么。
- 前端页面里用 `conversationHistory` 这个变量存这份历史，每轮拿响应里的 `history` 整个替换掉。

好处是服务重启不丢历史、不用处理多用户并发和清理；代价是请求体随轮数变长，而且服务端信任调用方传来的 `history` 内容（只校验类型，不校验里面写了什么），目前是自用小项目，暂时不处理。

## `/chat` 页面

`/chat` 返回一段 HTML，包含输入框、提问按钮和回答区。页面里的脚本做三件事：点按钮时用 `fetch` 向 `/ask` 发 POST，请求体带上输入框内容和 `conversationHistory`；拿到响应后把「问：… 答：…」追加到回答区；把响应里的 `history` 存下来供下一轮用。

回答区用 `textContent` 写入而不是 `innerHTML`，避免模型返回的内容被当 HTML 执行；容器设了 `white-space: pre-wrap`，换行才会真的显示成换行。

页面里写 JS 的换行转义要写 `\\n`：这段 HTML 是放在 Python 三引号字符串里返回的，写成 `\n` 会被 Python 先变成真换行符，浏览器收到一个没闭合的 JS 字符串，整个脚本报语法错误、一行都不执行。

## 已知局限

- 当前固定取前 2 条、没有分数阈值，所以「1+1等于几」这类无关问题也会拼进 2 条资料；实测 0.5 可作为门槛，还没写进代码。
- 向量检索不是万能的：「南京有什么好吃的」拿到 0.4914，因为「南京」也出现在办公地点那条里，词面重合会抬高分数。阈值是用来挡这种情况的。
- 分数不是普适标尺：换 embedding 模型、换知识库内容，整体分数会漂移，0.5 只是拿当前 7 行数据试出来的经验值。
- 每次请求都在等模型返回，接口没有设超时，模型慢的时候页面会一直等。
- 页面上的回答原样显示模型返回的文本，Markdown 的 `**` 粗体标记会直接露出来；空输入点提问会显示 `undefined`。
- 启动时建索引的代码在模块顶层，密钥失效或断网会让服务直接起不来，不像 `/ask` 里那样有 502 兜底。
- `main.py` 里所有代码都在一个文件，练习够用，项目变大后需要拆分。

## 提交习惯

commit message 写做了什么事，比如「请求体参数_Field类型注解practice」「FastAPI接入rag项目2」。
