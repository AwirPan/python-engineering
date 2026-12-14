from fastapi import FastAPI,Path,Query,HTTPException
from pydantic import BaseModel,Field
import os
import requests
from dotenv import load_dotenv
load_dotenv()
api_key = os.getenv("DEEPSEEK_API_KEY")
api_url = "https://api.deepseek.com/chat/completions"
headers = {"Authorization": "Bearer " + api_key}
knowledge_lines = open("knowledge.txt", encoding="utf-8").read().splitlines()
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
    messages = [{"role": "user", "content": content}]
    payload = {"model": "deepseek-flash", "messages": messages}
    response=requests.post(api_url, headers=headers, json=payload)
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="模型请求失败，状态码：" + str(response.status_code))
    answer=response.json()["choices"][0]["message"]["content"]
    return {"answer": answer}