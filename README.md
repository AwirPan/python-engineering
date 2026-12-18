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
  "answer": "蓝隼-7。",
  "history": [
    {"role": "user", "content": "内部项目代号 蓝隼-7。\n内部项目代号是什么"},
    {"role": "assistant", "content": "蓝隼-7。"}
  ]
}
```

上面是实际跑出来的结果：这一问只有「内部项目代号 蓝隼-7。」过了 0.5 的门槛，所以 `content` 里只有一条资料，不是固定两条。

处理流程：

1. `get_embedding(question)` 把问题变成 1024 维向量；服务启动时已用同样的函数把 7 行知识库各转一次，存在 `knowledge_embeddings` 里，两个列表下标对齐。
2. 用 `cosine_similarity` 逐条算问题向量与知识库向量的余弦相似度，得到 `similarity_scores`。
3. 把分数和原文配对后按分数降序排，先取前 `top_k`（当前 2）条，再用 `score_threshold`（当前 0.5）过滤，得到 `top_lines`。
4. `top_lines` 非空时，用换行拼成 `retrieved_context` 放在问题前面组成 `content`；为空则不带资料，`content` 就是原问题。再拼上 `history` 组成纯对话的 `messages`。
5. 发请求时，在 `payload` 的 `messages` 前面临时拼一条 `role: system` 的规则消息（见下节），用 `requests.post` 调 DeepSeek 的 `chat/completions`；非 200 时抛 502，错误信息里带上游状态码。
6. 从 `choices[0]["message"]["content"]` 取回答，追加成一条 `assistant` 消息，作为新的 `history` 一起返回。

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

「代号叫什么」不含「内部项目代号」这个标签，字面匹配必然零命中，但向量分数仍有 0.5552，这就是换成语义检索的价值。0.5 能把这两组分开，代码里已用 `score_threshold` 把这条线写进去了：低于它的条目一律不进 `content`，一条都没过就完全不带资料提问。

## 防幻觉：system 约束

`SYSTEM_PROMPT` 是一句常量：「要求只依据提供的资料回答，资料没提到就直说不知道，不要自行推测或编造」。它在 `payload` 里作为 `role: system` 的消息排在最前面，作用是给"检索到的资料"配一条使用规则——原来只是把资料塞进 user 消息，模型爱用不用、用完还可能自己补；现在明确要求它别越过资料。

实测「蓝隼-7 是什么颜色的」：这题分数 0.7166，资料确实被带进去了，但里面没有颜色。加了约束后模型回答「资料未提到蓝隼-7的颜色，我不知道」；用同样的 `content` 去掉 system 消息直接问上游，模型会开始从代号字面推测颜色。差别不是"瞎编 vs 不瞎编"，而是允不允许模型自己往前走一步。

一个设计选择：system 消息**只在 `payload` 里临时拼一次**，不拼进 `messages`。因为 `messages` 会经 `updated_messages` 返回给前端、存成 `conversationHistory`、下一轮原样带回来；若每轮都 prepend 一条，history 里会累积多份 system。实测返回的 `history` 只有 `user` 和 `assistant` 两种 role。

这是 prompt 层的软约束，不是硬隔离：模型偶尔仍会不听话，资料本身写错也照样照着答。更硬的做法是检索阶段没答案就直接拒答、不调生成模型，或者加引用溯源。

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

- 阈值只挡得住明显无关的，挡不住擦边的：「谁在负责这个项目」带进去的 2 条资料里，「立项日期」并不相干（分数 0.5141 刚过线）。它是分数下限，不是语义判断。
- 向量检索不是万能的：「南京有什么好吃的」拿到 0.4914，因为「南京」也出现在办公地点那条里，词面重合会抬高分数；这次刚好被 0.5 挡住。
- 分数不是普适标尺：换 embedding 模型、换知识库内容，整体分数会漂移，0.5 只是拿当前 7 行数据试出来的经验值，换数据要重测。
- 每次请求都在等模型返回，接口没有设超时，模型慢的时候页面会一直等。
- 页面上的回答原样显示模型返回的文本，Markdown 的 `**` 粗体标记会直接露出来；空输入点提问会显示 `undefined`。
- 启动时建索引的代码在模块顶层，密钥失效或断网会让服务直接起不来，不像 `/ask` 里那样有 502 兜底。
- `main.py` 里所有代码都在一个文件，练习够用，项目变大后需要拆分。

## 提交习惯

commit message 写做了什么事，比如「请求体参数_Field类型注解practice」「FastAPI接入rag项目2」。
