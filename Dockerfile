FROM python:3.14-alpine AS build
WORKDIR /src
COPY pyproject.toml LICENSE README.md ./
COPY src ./src
RUN pip wheel --no-cache-dir --no-deps --wheel-dir /dist .

FROM python:3.14-alpine
# git is for --diff-base. The mounted repository belongs to another user, which git refuses by default.
RUN apk add --no-cache git && git config --system --add safe.directory '*'
COPY --from=build /dist /tmp/dist
RUN pip install --no-cache-dir --no-deps --no-index /tmp/dist/*.whl
USER 65532:65532
WORKDIR /work
ENTRYPOINT ["mutov"]
