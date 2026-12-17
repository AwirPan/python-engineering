from fastapi import FastAPI,Path,Query,HTTPException
from pydantic import BaseModel,Field
from fastapi.responses import HTMLResponse
import os
import requests
from dotenv import load_dotenv
load_dotenv()
api_key = os.getenv("DEEPSEEK_API_KEY")
embedding_api_key = os.getenv("SILICONFLOW_API_KEY")
embedding_url = "https://api.siliconflow.cn/v1/embeddings"
embedding_headers = {"Authorization": "Bearer " + embedding_api_key}
api_url = "https://api.deepseek.com/chat/completions"
headers = {"Authorization": "Bearer " + api_key}
knowledge_lines = open("knowledge.txt", encoding="utf-8").read().splitlines()

def get_embedding(text):
    embedding_payload = {"model": "BAAI/bge-m3", "input": text}
    embedding_response=requests.post(embedding_url, headers=embedding_headers, json=embedding_payload)
    return embedding_response.json()["data"][0]["embedding"]

def cosine_similarity(vec_a, vec_b):
    dot_product = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = sum(a * a for a in vec_a) ** 0.5
    norm_b = sum(b * b for b in vec_b) ** 0.5
    return dot_product / (norm_a * norm_b)

app = FastAPI()
@app.get("/")
async def root():
    return {"message": "Hello World"}

books=["西游记","红楼梦","水浒传","三国演义"]
@app.get("/hello/{name}")
async def say_hello(name: str):
    return {"message": f"Hello, {name}"}

@app.get("/Hi/{name}")
async def say_hi(name: str):
    return {"message":f"Hi,{name},欢迎学习FastAPI，已经为你准备好了专属的{name}老师"}

@app.get("/books/{id}")
async def get_book(id:int=Path(...,ge=1,le=4,description="书本编号范围：1-4")):
    return {f"这是第{id}本书，书名是{books[id-1]}"}

@app.get("/news/new_lists")
async def get_new_lists(
        skip:int=Query(0,description="跳过的记录数",lt=100),
        limit:int=Query(10,description="返回的记录数"),
):
    return {f"skip:{skip},limit:{limit}"}

class User(BaseModel):
    username:str=Field(default="张三",min_length=2,max_length=10,description="用户名,长度要求2-10个字")
    password:str=Field(...,min_length=6,max_length=15,description="用户密码")
class AskRequest(BaseModel):
    question:str=Field(...,min_length=1,max_length=200,description="用户提问内容，长度 1-200 字")
    history: list[dict] = Field(default_factory=list, description="之前的对话记录，每项含 role 和 content")
@app.post("/register")
async def register(user: User):
    return user

@app.post("/ask")
async def ask(ask_request: AskRequest):
    matched_lines = []
    for line in knowledge_lines:
        tag = line.split(" ")[0]
        if tag in ask_request.question:
            matched_lines.append(line)
    if matched_lines:
        retrieved_context = "\n".join(matched_lines)
        content = retrieved_context + "\n" + ask_request.question
    else:
        content = ask_request.question
    messages = ask_request.history + [{"role": "user", "content": content}]
    payload = {"model": "deepseek-flash", "messages": messages}
    response=requests.post(api_url, headers=headers, json=payload)
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="模型请求失败，状态码：" + str(response.status_code))
    answer=response.json()["choices"][0]["message"]["content"]
    updated_messages = messages + [{"role": "assistant", "content": answer}]
    return {"answer": answer, "history": updated_messages}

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
sendButton.addEventListener("click", async () => {
    const response = await fetch("/ask", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({question: questionInput.value, history: conversationHistory})
    });
    const data = await response.json();
    answerBox.textContent += "问：" + questionInput.value + "\\n答：" + data.answer + "\\n\\n";
    if (data.history) {
        conversationHistory = data.history;
    }
    questionInput.value = "";
});
</script>
</body>
</html>"""