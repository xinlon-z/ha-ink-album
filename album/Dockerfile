FROM python:3.13-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends g++ fonts-dejavu-core
COPY halftone.cpp /tmp/
RUN g++ -O3 -std=c++17 /tmp/halftone.cpp -o /tmp/halftone
FROM python:3.13-slim
WORKDIR /app
COPY --from=build /usr/share/fonts/truetype/dejavu /usr/share/fonts/truetype/dejavu
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py frame.py index.html fallback.jinja halftone.cpp ./
COPY samples/ samples/
COPY --from=build /tmp/halftone .private/halftone
RUN touch .private/halftone
ENV PYTHONUNBUFFERED=1 TZ=Asia/Shanghai
CMD ["python","server.py"]
