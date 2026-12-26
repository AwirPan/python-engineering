from fastapi import FastAPI,Path,Query,HTTPException
from pydantic import BaseModel,Field
from fastapi.responses import HTMLResponse
import os
from typing import Literal
import requests
from dotenv import load_dotenv
load_dotenv()
api_key = os.getenv("DEEPSEEK_API_KEY")
embedding_api_key = os.getenv("SILICONFLOW_API_KEY")
embedding_url = "https://api.siliconflow.cn/v1/embeddings"
embedding_headers = {"Authorization": "Bearer " + embedding_api_key}
api_url = "https://api.deepseek.com/chat/completions"
REQUEST_TIMEOUT_SECONDS = 30
TOP_K = 2
MAX_HISTORY_CHARACTERS = 8000
MAX_HISTORY_MESSAGES = 20
SCORE_THRESHOLD = 0.5
GENERATION_MODEL = "deepseek-flash"
EMBEDDING_MODEL = "BAAI/bge-m3"
headers = {"Authorization": "Bearer " + api_key}
try:
    with open("knowledge.txt", encoding="utf-8") as knowledge_file:
        knowledge_lines = knowledge_file.read().splitlines()
except FileNotFoundError as error:
    raise RuntimeError("知识库文件 knowledge.txt 读不到，检查文件是否在项目根目录") from error
if not knowledge_lines:
    raise RuntimeError("知识库文件 knowledge.txt 没有内容，至少要有 1 行资料")

def get_embedding(text):
    embedding_payload = {"model": EMBEDDING_MODEL, "input": text}
    embedding_response=requests.post(embedding_url, headers=embedding_headers, json=embedding_payload, timeout=REQUEST_TIMEOUT_SECONDS)
    embedding_response.raise_for_status()
    return embedding_response.json()["data"][0]["embedding"]

def cosine_similarity(vec_a, vec_b):
    if len(vec_a) != len(vec_b):
        raise ValueError("两个向量维度不一致，检查 EMBEDDING_MODEL 是否换过")
    dot_product = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = sum(a * a for a in vec_a) ** 0.5
    norm_b = sum(b * b for b in vec_b) ** 0.5
    return dot_product / (norm_a * norm_b)

try:
    knowledge_embeddings = [get_embedding(line) for line in knowledge_lines]
except requests.exceptions.RequestException as error:
    raise RuntimeError("启动建索引失败：向量化服务不可用或超时，检查 SILICONFLOW_API_KEY 和网络") from error
SYSTEM_PROMPT="如果提供了资料，就只依据资料回答，并在回答中用资料前面的编号标注来源，例如 [1]；资料没提到就直说不知道，不要自行推测或编造；如果没有提供资料，就按常识正常回答"
app = FastAPI()

class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., max_length=2000)

class AskRequest(BaseModel):
    question:str=Field(...,min_length=1,max_length=200,description="用户提问内容，长度 1-200 字")
    history: list[ChatMessage] = Field(default_factory=list, max_length=MAX_HISTORY_MESSAGES, description="之前的对话记录，每项含 role 和 content，最多 20 条")

@app.post("/ask")
async def ask(ask_request: AskRequest):
    question = ask_request.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail="提问内容不能全是空白")
    history_characters = sum(len(message.content) for message in ask_request.history)
    if history_characters > MAX_HISTORY_CHARACTERS:
        raise HTTPException(status_code=422, detail="历史消息总字数超过上限，请开新对话")
    try:
        question_embedding = get_embedding(question)
    except requests.exceptions.Timeout:
        raise HTTPException(status_code=504, detail="问题向量化超时，请稍后重试")
    except requests.exceptions.RequestException:
        raise HTTPException(status_code=502, detail="问题向量化失败，请稍后重试")
    try:
        similarity_scores = [cosine_similarity(question_embedding, embedding) for embedding in knowledge_embeddings]
    except (ValueError, ZeroDivisionError):
        raise HTTPException(status_code=500, detail="向量计算失败，检查 EMBEDDING_MODEL 配置")
    scored_lines = sorted(zip(similarity_scores, knowledge_lines), reverse=True)
    top_lines = [line for score, line in scored_lines[:TOP_K] if score >= SCORE_THRESHOLD]
    if top_lines:
        numbered_lines = ["[" + str(line_number) + "] " + line for line_number, line in enumerate(top_lines, start=1)]
        retrieved_context = "\n".join(numbered_lines)
        content = retrieved_context + "\n" + question
    else:
        content = question
    history_messages = [{"role": message.role, "content": message.content} for message in ask_request.history]
    messages = history_messages + [{"role": "user", "content": content}]
    payload = {"model": GENERATION_MODEL, "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + messages}
    try:
        response = requests.post(api_url, headers=headers, json=payload, timeout=REQUEST_TIMEOUT_SECONDS)
    except requests.exceptions.Timeout:
        raise HTTPException(status_code=504, detail="模型请求超时，请稍后重试")
    except requests.exceptions.RequestException:
        raise HTTPException(status_code=502, detail="模型请求失败，请稍后重试")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="模型请求失败，状态码：" + str(response.status_code))
    try:
        answer = response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise HTTPException(status_code=502, detail="模型返回格式异常，请稍后重试")
    if not isinstance(answer, str):
        raise HTTPException(status_code=502, detail="模型返回内容不是文本，请稍后重试")
    if not answer.strip():
        raise HTTPException(status_code=502, detail="模型返回内容为空，请稍后重试")
    updated_messages = messages + [{"role": "assistant", "content": answer}]
    return {"answer": answer, "history": updated_messages[-MAX_HISTORY_MESSAGES:],"sources":top_lines}

@app.get("/chat", response_class=HTMLResponse)
async def chat_page():
    return """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>知识库问答</title></head>
<body>
<h1>知识库问答</h1>
<input id="question" type="text" placeholder="输入你的问题">
<button id="send">提问</button>
<div id="answer" style="white-space: pre-wrap;"></div>
<script>
const questionInput = document.getElementById("question");
const sendButton = document.getElementById("send");
const answerBox = document.getElementById("answer");
let conversationHistory = [];
const MAX_HISTORY_LENGTH = 20;
sendButton.addEventListener("click", async () => {
    sendButton.disabled = true;
    try {
        let response;
        let data;
        try {
            response = await fetch("/ask", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({question: questionInput.value, history: conversationHistory})
            });
            data = await response.json();
        } catch (error) {
            answerBox.textContent += "问：" + questionInput.value + "\\n答：请求失败（没拿到服务响应）\\n\\n";
            questionInput.value = "";
            return;
        }
        if (!response.ok) {
            const detailText = Array.isArray(data.detail) ? data.detail.map(item => item.msg || JSON.stringify(item)).join("；") : (data.detail || "未知错误");
            answerBox.textContent += "问：" + questionInput.value + "\\n答：请求失败（" + response.status + "）：" + detailText + "\\n\\n";
            questionInput.value = "";
            return;
        }
        const sourcesText = data.sources && data.sources.length > 0 ? data.sources.map((source, index) => "[" + (index + 1) + "] " + source).join("；") : "（本轮未使用资料）";
        answerBox.textContent += "问：" + questionInput.value + "\\n答：" + data.answer + "\\n参考：" + sourcesText + "\\n\\n";
        if (data.history) {
            conversationHistory = data.history.slice(-MAX_HISTORY_LENGTH);
        }
        questionInput.value = "";
    } finally {
        sendButton.disabled = false;
    }
});
questionInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
        sendButton.click();
    }
});
</script>
</body>
</html>"""