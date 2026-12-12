from fastapi import FastAPI,Path,Query
from pydantic import BaseModel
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
    username: str
    password:str
@app.post("/register")
async def register(user: User):
    return user