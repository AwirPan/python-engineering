# python-engineering

FastAPI 学习与练习用仓库。把之前 `rag-demo` 里的知识库问答搬到了接口上，加了一个能在浏览器里直接对话的页面，后来又把标签字面匹配换成了向量检索，再补了引用标注：检索到的资料编号后给模型，回答里用 [1] 标出处，页面参考行按同一顺序编号。跟随课程敲的参数练习路由已清理，现在只保留两个业务接口。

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

注意：服务要在项目根目录启动，因为 `knowledge.txt` 是按相对路径读取的，读不到时会抛 `RuntimeError: 知识库文件 knowledge.txt 读不到，检查文件是否在项目根目录`；改了 `.env` 必须手动重启服务，`--reload` 只监视 `.py` 文件。

## 文件

- `main.py`：两个接口、向量化函数、相似度函数、页面 HTML 都在这一个文件里。
- `knowledge.txt`：知识库，每行一条，格式是「标签 空格 内容」。标签不再是检索依据，只是让内容读起来更清楚。
- `.gitignore`：忽略虚拟环境、`__pycache__`、`.env`。

## 接口

| 方法 | 路径 | 说明 | 参数位置 |
|---|---|---|---|
| POST | `/ask` | 问答接口，带向量检索和多轮上下文 | JSON 体 |
| GET | `/chat` | 对话页面（HTML） | 无 |

`/docs` 是 FastAPI 自动生成的接口文档，参数约束、必填项、说明都在里面，调接口不用手写测试代码。测 `/ask` 时点 `Try it out`，把 Request body 整框换成 `{"question": "代号叫什么"}` 即可；自动生成的 `additionalProps` 示例占位要删掉，否则 `history` 里会混入一条没有 `role`/`content` 的消息，现在会被 `ChatMessage` 的校验直接挡成 422（以前是混进上游请求，DeepSeek 返回 422、接口再转成 502）。

## `/ask` 的用法

请求体：

```json
{
  "question": "内部项目代号是什么",
  "history": []
}
```

- `question`：必填，1-200 字，由 Pydantic 在进入 `/ask` 前校验（`min_length=1`、`max_length=200`，量的是原始字符串）。进 `/ask` 后第一件事是对它 `ask_request.question.strip()` 去掉首尾空白得到局部变量 `question`，结果为空（全是空格、制表符、换行）就手动抛 422「提问内容不能全是空白」；后面向量化和拼 `content` 都用这个 `question`，首尾空格不再带进检索和 prompt。长度校验发生在 `strip()` 之前，所以 `"  199 字  "` 也能过 200 字限制，只是数据先被清理过。
- `history`：可选，之前的对话记录，每项是 `{"role": "user" 或 "assistant", "content": "..."}`，不传默认空列表。类型写成 `list[ChatMessage]`，由 Pydantic 模型校验：`role` 只能是 `user` 或 `assistant`（`Literal` 枚举），`content` 必须是字符串且用 `Field(..., max_length=2000)` 限制单条最多 2000 字（超了报 `String should have at most 2000 characters`），缺字段或取值不对直接 422，不用在函数里自己写判断；`AskRequest.history` 上的 `Field(max_length=MAX_HISTORY_MESSAGES)` 还限制最多 20 条（约 10 轮问答，常量在配置区、当前 20），超了同样 422，报 `List should have at most 20 items...`。此外 `/ask` 里用 `history_characters` 累加 `history_messages` 各条的 `content` 长度，超过配置区常量 `MAX_HISTORY_CHARACTERS`（当前 8000）就手动抛 422「历史消息总字数超过上限，请开新对话」——这是本项目两处手动抛的 422 之一（另一处是提问 `strip()` 后为空），其余 422 都由 Pydantic 自动产生。于是条数、单条字长、总字数三层都封了顶。20、2000、8000 都是拍出来的经验值，不是普适上限。服务端会先用 `history_messages` 把模型对象转成 dict 列表再拼进 `messages`，因为 `requests.post(json=...)` 不认识 Pydantic 对象。

响应：

```json
{
  "answer": "蓝隼-7。",
  "history": [
    {"role": "user", "content": "[1] 内部项目代号 蓝隼-7。\n内部项目代号是什么"},
    {"role": "assistant", "content": "蓝隼-7。"}
  ],
  "sources": ["内部项目代号 蓝隼-7。"]
}
```

命中情况来自实测：这一问只有「内部项目代号 蓝隼-7。」过了 0.5 的门槛，所以 `content` 里只有一条资料，不是固定两条。按当前代码，这条资料在 `history` 里会带 `[1] ` 前缀，在 `sources` 里不带；`answer` 里的引用标注是软约束，模型这轮标不标 `[1]` 都不算错，示例按没标时写。

- `answer`：模型回答。
- `history`：更新后的对话，下一轮原样带回。服务端在返回前用 `updated_messages[-MAX_HISTORY_MESSAGES:]` 裁成最后 20 条，超过时丢掉最老的消息；所以响应里的 `history` 满足下一轮请求的条数约束，可以直接复用，不用担心比 `Field(max_length=...)` 允许的多。
- `sources`：本轮真正拼进 `content` 的资料行，零命中时是空数组。它和 `history[0]["content"]` 前面的资料部分是同一批行、顺序一致，只是 `history` 里多了 `[1] [2]` 编号前缀；不是另算一份，用来交代回答的依据。

处理流程：

进函数后先 `question = ask_request.question.strip()`，为空就抛 422「提问内容不能全是空白」；之后所有流程都用这个 `question`，不再碰 `ask_request.question`。接着用 `history_characters` 累加 `ask_request.history` 各条 `content` 的字数，超过配置区常量 `MAX_HISTORY_CHARACTERS`（当前 8000）就手动抛 422「历史消息总字数超过上限，请开新对话」——这里用的是模型对象的 `message.content` 属性访问，不是 dict 取值。这两道检查都排在任何外部调用之前，所以超限或纯空白不会白白发一次向量化请求，也不会被向量化的 502/504 盖掉真正原因。下面 1–6 步都是这两道检查通过之后的流程。

1. `get_embedding(question)` 把问题变成 1024 维向量；服务启动时已用同样的函数把 7 行知识库各转一次，存在 `knowledge_embeddings` 里，两个列表下标对齐。`get_embedding` 里在 `post` 之后先调 `raise_for_status()`，上游非 2xx 时才抛 `HTTPError`，不会往下 `.json()["data"]` 撞 `KeyError`。这次调用被 `try` 包住：`Timeout` 在前、转 504「问题向量化超时，请稍后重试」，其余 `RequestException`（如 401/429）转 502「问题向量化失败，请稍后重试」——`Timeout` 是 `RequestException` 的子类，顺序反过来 504 就永远走不到。
2. 用 `cosine_similarity` 逐条算问题向量与知识库向量的余弦相似度，得到 `similarity_scores`。这一步也被 `try` 包住，`except (ValueError, ZeroDivisionError)` 接住后转成 500「向量计算失败，检查 EMBEDDING_MODEL 配置」——`ValueError` 来自维度不一致，`ZeroDivisionError` 来自某条向量全零（模长为 0）；选 500 是因为这不是上游返回了错，而是本地索引/向量数据不对，属于配置或数据错误；由 `HTTPException` 返回 JSON，前端 `response.ok` 分支能读出中文提示，不再是未捕获异常的纯文本。文案写「向量计算失败」而不是只写维度不一致，是因为两类共用这个出口、不再区分。
3. 把分数和原文配对后按分数降序排，先取前 `TOP_K`（当前 2）条，再用 `SCORE_THRESHOLD`（当前 0.5）过滤，得到 `top_lines`。这两个值和 `REQUEST_TIMEOUT_SECONDS`、两个模型名都在模块顶部配置区，调检索行为不用进 `/ask` 里找；原来的局部 `top_k`、`score_threshold` 已挪上来改成全大写，函数里直接引用、不用 `global`。
4. `top_lines` 非空时，先用 `enumerate(top_lines, start=1)` 给每行加 `[1] [2]` 前缀得到 `numbered_lines`，再用换行拼成 `retrieved_context` 放在问题前面组成 `content`；为空则不带资料，`content` 就是原问题。再用 `history_messages` 把 `ChatMessage` 对象列表转成 dict 列表，拼上本轮问题组成纯对话的 `messages`。
5. 发请求时，在 `payload` 的 `messages` 前面临时拼一条 `role: system` 的规则消息（见下节），`model` 取自配置区常量 `GENERATION_MODEL`（当前 `deepseek-flash`），用 `requests.post` 调 DeepSeek 的 `chat/completions`，并传 `timeout=REQUEST_TIMEOUT_SECONDS`（当前 30 秒）；`requests.exceptions.Timeout` 被接住后转成 504「模型请求超时，请稍后重试」，其余 `RequestException`（DNS 解析失败、连接重置、SSL 错误等）转 502「模型请求失败，请稍后重试」，非 200 时也抛 502 但文案带上游状态码；即使 200，取 `answer` 那行也用 `try` 包住 `(ValueError, KeyError, IndexError, TypeError)`，响应体不是预期结构时转 502「模型返回格式异常，请稍后重试」；取到 `answer` 后还有两条顺序固定的检查：先 `isinstance(answer, str)`，不是字符串（比如上游返回 `"content": null`）转 502「模型返回内容不是文本，请稍后重试」，避免把 `None` 写进 `history`、让下一轮被 `ChatMessage` 挡成 422，也避免后面 `.strip()` 抛 `AttributeError`；再 `answer.strip()`，空串或纯空白转 502「模型返回内容为空，请稍后重试」。两条顺序不能反，类型检查在前才有 `.strip()` 可调。五类 502 靠文案区分（带「状态码」/不带/「格式异常」/「不是文本」/「内容为空」），解析那行只捕那四类异常、不用 `except Exception`，避免掩盖代码自身的错误。两处 504 文案不同，看错误就能分清卡在向量化还是生成。
6. 从 `choices[0]["message"]["content"]` 取回答，追加成一条 `assistant` 消息得到 `updated_messages`；返回时 `history` 用 `updated_messages[-MAX_HISTORY_MESSAGES:]` 只取最后 20 条，和 `answer`、`sources`（即 `top_lines`）一起返回。入参的 `history` 已经用同一个常量封过 20 条，本轮再拼上 user 和 assistant 两条最多 22 条，不裁就会出现「返回的 history 比下一轮允许带入的还多」，在 `/docs` 里把响应原样带回去直接 422。

## 向量检索是怎么做的

`get_embedding(text)` 调 `https://api.siliconflow.cn/v1/embeddings`，请求体是 `{"model": EMBEDDING_MODEL, "input": text}`（`EMBEDDING_MODEL` 在配置区，当前 `"BAAI/bge-m3"`），取 `response.json()["data"][0]["embedding"]`。bge-m3 输出 1024 维；换向量模型时要确认维度不变，否则 `cosine_similarity` 里的 `zip` 会按短的静默截断、算出不报错的错分数——现在函数开头有 `len(vec_a) != len(vec_b)` 检查，不等就抛 `ValueError`，不再静默算错。DeepSeek 官方 API 不提供 embedding 端点，所以"生成"和"向量化"分给两家服务。

`cosine_similarity(vec_a, vec_b)` 用纯 Python 实现余弦相似度：先检查两个向量长度相等，再点积除以两个向量模长之积，值在 -1 到 1 之间，越接近 1 说明两段文本语义越接近。返回值不是概率也不是正确率，只是两个 1024 维向量夹角的余弦。长度不等时抛 `ValueError`，某条向量全零（模长为 0）时 `dot_product / (norm_a * norm_b)` 抛 `ZeroDivisionError`；`/ask` 里用 `except (ValueError, ZeroDivisionError)` 一起接住，转成 500「向量计算失败，检查 EMBEDDING_MODEL 配置」（换模型或脏数据会触发，属于配置/数据错误，吵闹失败好过静默给错答案）。共用一句文案的代价是排查时分不出是哪一种，只能靠 500 之前的日志或临时 mock 定位。

一个设计选择：超时异常**不在 `get_embedding` 里转成 `HTTPException`**，只让它往上冒，由 `/ask` 接住翻译。因为这个函数还被模块顶层建索引时调用，那里没有请求上下文，抛 `HTTPException` 只会变成一个普通异常对象、服务起不来且报错莫名。翻译权交给有请求上下文的调用方。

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

「代号叫什么」不含「内部项目代号」这个标签，字面匹配必然零命中，但向量分数仍有 0.5552，这就是换成语义检索的价值。0.5 能把这两组分开，代码里已用配置区常量 `SCORE_THRESHOLD` 把这条线写进去了：低于它的条目一律不进 `content`，一条都没过就完全不带资料提问。

## 防幻觉：system 约束

`SYSTEM_PROMPT` 是一句常量：「如果提供了资料，就只依据资料回答，并在回答中用资料前面的编号标注来源，例如 [1]；资料没提到就直说不知道，不要自行推测或编造；如果没有提供资料，就按常识正常回答」。它在 `payload` 里作为 `role: system` 的消息排在最前面，作用是给"检索到的资料"配一条使用规则——原来只是把资料塞进 user 消息，模型爱用不用、用完还可能自己补；现在明确要求它别越过资料，还要标出用的哪条。

措辞里区分两种情况是有必要的：资料是拼在 user 消息 `content` 前面的，零命中时 `content` 就是原问题、没有任何资料行。最初写成「只依据提供的资料回答」，模型在零命中时也按字面拒答，连「1+1等于几」都答「资料里没提到，我不知道」。改成「带资料才受约束、没带资料按常识答」后，实测「1+1等于几」答「1+1等于2。」，而「蓝隼-7 是什么颜色的」仍答「资料只提到内部项目代号，没有说明其颜色，因此不知道」——后者分数 0.7166、资料确实带进去了但里面没答案，正是该拒答的那类。

实测「蓝隼-7 是什么颜色的」：这题分数 0.7166，资料确实被带进去了，但里面没有颜色。加了约束后模型回答「资料未提到蓝隼-7的颜色，我不知道」；用同样的 `content` 去掉 system 消息直接问上游，模型会开始从代号字面推测颜色。差别不是"瞎编 vs 不瞎编"，而是允不允许模型自己往前走一步。

一个设计选择：system 消息**只在 `payload` 里临时拼一次**，不拼进 `messages`。因为 `messages` 会经 `updated_messages` 返回给前端、存成 `conversationHistory`、下一轮原样带回来；若每轮都 prepend 一条，history 里会累积多份 system。实测返回的 `history` 只有 `user` 和 `assistant` 两种 role。

这是 prompt 层的软约束，不是硬隔离：模型偶尔仍会不听话，资料本身写错也照样照着答。更硬的做法是检索阶段没答案就直接拒答、不调生成模型。

## 引用标注

三处配合起来才成：后端用 `numbered_lines` 给资料加 `[1] [2]` 前缀后拼进 `content`，`SYSTEM_PROMPT` 要求模型在回答里用编号标出处，前端把 `sources` 按同一顺序 `map` 出编号再显示。所以回答里的 `[1]` 能对上参考行的第 1 条。

编号每轮都从 `[1]` 重新开始，只在本轮内有效，不跨轮沿用；后端不解析 `[1]`、也不检查模型有没有标，标错或漏标都只是文本，不会有代码报错，也不会被拦下来。

## 多轮上下文是怎么做的

服务端**不保存任何对话状态**，历史全靠调用方保管：

- 第一次请求不传 `history`（或传空数组），服务端按一问一答处理，返回的 `history` 里有本轮的两条消息。
- 下一次请求把上次返回的 `history` 原样带上，服务端在它后面拼上新的问题，一起发给模型，所以模型能看到前面说过什么。
- 前端页面里用 `conversationHistory` 这个变量存这份历史，每轮拿响应里的 `history` 整个替换掉。

好处是服务重启不丢历史、不用处理多用户并发和清理；代价是请求体随轮数变长，所以后端用配置区常量 `MAX_HISTORY_MESSAGES`（当前 20，同时用在 `Field(max_length=...)` 和返回时的裁剪）封条数、`max_length=2000` 封单条字长、`MAX_HISTORY_CHARACTERS`（8000）封总字数，前端也用 `MAX_HISTORY_LENGTH = 20` 把每轮存下来的 `history` 截断成最后 20 条，后端返回裁剪加前端截断、三处值对齐后不会聊到一半开始报 422。这是丢掉最老的消息换来的，不是保住全部上下文。`history` 的结构由 `ChatMessage` 校验，只管 `role` 取值和 `content` 类型与长度，内容是不是真实发生过的对话仍无法判断，调用方完全可以伪造一份；目前是自用小项目，暂时不处理。

## `/chat` 页面

`/chat` 返回一段 HTML，包含输入框、提问按钮和回答区。页面里的脚本做三件事：点按钮时用 `fetch` 向 `/ask` 发 POST，请求体带上输入框内容和 `conversationHistory`；拿到响应后把「问：… 答：… 参考：…」追加到回答区；把响应里的 `history` 用 `slice(-MAX_HISTORY_LENGTH)` 截成最后 20 条，存进 `conversationHistory` 供下一轮用——`MAX_HISTORY_LENGTH` 和后端配置区的 `MAX_HISTORY_MESSAGES` 是两份手写的值，改一边要记得改另一边（后端里 `Field(max_length=...)` 和返回裁剪共用后者，只有一处要改）。

「参考：」那行由 `sourcesText` 拼出：`sources` 非空就先给每行加上 `[1] [2]` 编号、再用 `；` 连起来，为空则显示「（本轮未使用资料）」，所以页面上能直接看出这一轮检索有没有带资料、以及第几条是哪条。编号用 `map((source, index) => ...)` 加，`index + 1` 和后端 `enumerate(..., start=1)` 对齐。

`fetch` 和 `response.json()` 一起放在 `try` 里：连不上服务、或响应体不是 JSON（比如 FastAPI 未捕获异常返回的 500），都会在 `catch` 里显示「答：请求失败（没拿到服务响应）」并 `return`。拿到响应后先用 `response.ok` 判一次：为假就显示「答：请求失败（状态码）：detail」并 `return`，不再往下读 `data.answer`、`data.history`、`data.sources`。`detail` 可能是数组（Pydantic 校验失败时每项带 `msg`），先用 `detailText` 把各条的 `msg` 用 `；` 连成一行文字再显示；取不到时兜底显示「未知错误」。所以 502、504 这类错误在页面上是一句人话，而不是 `undefined`；两处错误分支也都不会更新 `conversationHistory`。

整个处理逻辑外面又套了一层 `try/finally`：点击后先 `sendButton.disabled = true`，`finally` 里再设回 `false`。等待回答期间按钮点不动，防止手快点两下发出两份请求、把两份问答都塞进 `conversationHistory`；正常结束、`response.ok` 为假提前 `return`、`fetch` 或 `json()` 抛错进 `catch`，`return` 也不会跳过 `finally`，所以每条路径按钮都能恢复，不会卡死在禁用状态。

输入框上另挂了一个 `keydown` 监听：`event.key === "Enter"` 时调 `sendButton.click()`，也就是回车不算另一套逻辑，而是复用按钮点击的那套处理。好处是防连点的 `disabled` 对回车同样有效——浏览器不会对 `disabled` 的按钮派发 `click`，所以等待期间连按回车也发不出第二个请求；不用在键盘分支里再写一遍禁用判断。代价是这里依赖了「`disabled` 元素不派发 click」这条浏览器行为，如果以后把 `disabled` 换成别的方式（比如一个布尔标记），这条保护就要重新检查。

回答区用 `textContent` 写入而不是 `innerHTML`，避免模型返回的内容被当 HTML 执行；容器设了 `white-space: pre-wrap`，换行才会真的显示成换行。

页面里写 JS 的换行转义要写 `\\n`：这段 HTML 是放在 Python 三引号字符串里返回的，写成 `\n` 会被 Python 先变成真换行符，浏览器收到一个没闭合的 JS 字符串，整个脚本报语法错误、一行都不执行。

## 已知局限

- 阈值只挡得住明显无关的，挡不住擦边的：「谁在负责这个项目」带进去的 2 条资料里，「立项日期」并不相干（分数 0.5141 刚过线）。它是分数下限，不是语义判断。
- 向量检索不是万能的：「南京有什么好吃的」拿到 0.4914，因为「南京」也出现在办公地点那条里，词面重合会抬高分数；这次刚好被 0.5 挡住。
- 分数不是普适标尺：换 embedding 模型、换知识库内容，整体分数会漂移，0.5 只是拿当前 7 行数据试出来的经验值，换数据要重测。
- 三处 `requests.post`（启动建索引 7 次、`/ask` 向量化、`/ask` 生成）共用 `REQUEST_TIMEOUT_SECONDS`（当前 30 秒）。`/ask` 向量化那次：超时 504、其它 `RequestException` 502；生成那次：超时 504，其它 `RequestException`、上游非 200、200 但响应结构异常、200 但 `content` 不是字符串或为空都归 502（靠文案区分）。启动时那 7 次没有 HTTP 兜底（没有请求可回），`RequestException` 统一包成 `RuntimeError` 提示但服务仍起不来。`timeout` 管的是连接和两次收数据之间的等待，不是整个请求的硬上限。另外因为共用一份预算，「问题向量化超时」这条 504 分支没法单独稳定触发，目前只做过代码走查和正常路径回归；向量化的 502 分支同样难以稳定触发（密钥错会在启动阶段就被 `raise_for_status()` 拦成 `RuntimeError`）；生成那次的 `RequestException` → 502 分支可以把 `api_url` 临时换成不存在的域名来实测；「模型返回格式异常」「模型返回内容不是文本」「模型返回内容为空」这三条 502 真实上游不会返回，只能代码走查，或临时写 `response._content` / `answer = None` / `answer = "   "` 做 mock。
- 页面上的回答原样显示模型返回的文本，Markdown 的 `**` 粗体标记会直接露出来；空输入由 Pydantic 的 `min_length=1` 挡成 422、纯空白输入由 `/ask` 开头的 `strip()` 判空挡成 422，页面都能通过 `detailText` 显示人话提示，不再是 `undefined`。
- 启动时读知识库和建索引的代码都在模块顶层：`knowledge.txt` 读不到（文件被挪走、没在项目根目录启动）抛 `RuntimeError: 知识库文件 knowledge.txt 读不到…`，密钥失效、断网或超时抛 `RuntimeError: 启动建索引失败…`，两者都用 `from error` 保留原始异常链，服务都直接起不来。中文提示只出现在终端/启动日志，服务没监听端口，前端无从显示（这是有意的快速失败，不做静默降级）。另外读完会判断 `knowledge_lines` 是否为空，空内容抛 `RuntimeError: 知识库文件 knowledge.txt 没有内容…`，避免空索引让 RAG 静默失效（服务能起、每轮都零命中走常识）。文件读取只捕 `FileNotFoundError`，权限不足、编码不对仍抛原始异常，目前没管。
- `sources` 只是整行原文，编号也是按整行给的，不是段落级引用；回答里的 `[1]` 靠 prompt 要求，模型可能漏标或标错，没有代码校验。要真做到精确溯源还得做切块，让引用落到段落级。
- 零命中时按常识回答，此时模型不受资料约束，回答完全来自它自己的知识，无法溯源；这是「不误拒常识题」换来的取舍。`SYSTEM_PROMPT` 是 prompt 软约束，靠模型自己判断 user 消息里有没有资料行，措辞决定边界在哪，不是代码在做判断。
- `main.py` 里所有代码都在一个文件，练习够用，项目变大后需要拆分。

## 提交习惯

commit message 写做了什么事，比如「请求体参数_Field类型注解practice」「FastAPI接入rag项目2」。
