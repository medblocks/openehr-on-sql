FROM golang:1.24-alpine AS build
WORKDIR /src
COPY go.mod .
COPY main.go .
RUN go mod tidy && CGO_ENABLED=0 go build -ldflags="-s -w" -o /bench-go-pgx .

FROM alpine:3.21
WORKDIR /app
COPY --from=build /bench-go-pgx /app/bench-go-pgx
EXPOSE 8000
CMD ["/app/bench-go-pgx"]
