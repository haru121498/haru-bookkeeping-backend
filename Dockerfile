FROM --platform=linux/amd64 python:3.10-slim

WORKDIR /app

# 安装依赖
COPY requirements.txt .
RUN pip install --no-cache-dir --prefer-binary -r requirements.txt

# 复制源码
COPY . .

# 端口
EXPOSE 5000

# 启动
CMD ["python", "app.py"]
