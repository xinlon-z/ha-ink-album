# syntax=docker/dockerfile:1
FROM python:3.13-slim AS build
WORKDIR /build
RUN apt-get update && apt-get install -y --no-install-recommends g++ fonts-dejavu-core
# The store installs exactly the release asset checked by CI.
ADD --checksum=sha256:36014fa7a85a2b1456a200dd959d2346bef3b6dc40389fea5177bd3bf3694b76 https://github.com/xinlon-z/ha-ink-album/releases/download/v1.3.3/ink-album.tar /tmp/ink-album.tar
RUN tar -xf /tmp/ink-album.tar && g++ -O3 -std=c++17 ink_album/halftone.cpp -o /build/halftone
RUN pip install --no-cache-dir --require-hashes --only-binary=:all: --target=/build/deps -r requirements.txt

FROM python:3.13-slim
WORKDIR /app
COPY --from=build /usr/share/fonts/truetype/dejavu /usr/share/fonts/truetype/dejavu
COPY --from=build /build/deps /app/deps
COPY --from=build /build/ink_album /app/ink_album
COPY --from=build /build/halftone /app/ink_album/.private/halftone
RUN touch /app/ink_album/.private/halftone
ENV PYTHONPATH=/app/deps PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
CMD ["python","-m","ink_album"]
