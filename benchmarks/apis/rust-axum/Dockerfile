FROM rust:1-alpine AS build
RUN apk add --no-cache musl-dev
WORKDIR /src
COPY Cargo.toml .
COPY src ./src
RUN cargo build --release

FROM alpine:3.21
WORKDIR /app
COPY --from=build /src/target/release/bench-rust-axum /app/bench-rust-axum
EXPOSE 8000
CMD ["/app/bench-rust-axum"]
