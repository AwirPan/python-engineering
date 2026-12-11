from fastapi import FastAPI,Path

# 创建应用实例。启动命令 uvicorn main:app --reload 里的 "app" 指的就是这个对象
app = FastAPI()


# 装饰器把下面这个函数绑到 GET / 上：访问根路径时由它来处理请求
@app.get("/")
async def root():
    return {"message": "Hello World"}

books=["西游记","红楼梦","水浒传","三国演义"]
# {name} 是路径参数，访问 /hello/小明 时 name 的值就是 "小明"
@app.get("/hello/{name}")
async def say_hello(name: str):
    return {"message": f"Hello, {name}"}

@app.get("/Hi/{name}")
async def say_hi(name: str):
    return {"message":f"Hi,{name},欢迎学习FastAPI，已经为你准备好了专属的{name}老师"}

@app.get("/books/{id}")
async def get_book(id:int=Path(...,ge=1,le=4,description="书本编号范围：1-4")):
    return {f"这是第{id}本书，书名是{books[id-1]}"}
