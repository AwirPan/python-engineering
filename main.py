from fastapi import FastAPI,Path,Query
from pydantic import BaseModel,Field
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
    return {"question":ask_request.question}