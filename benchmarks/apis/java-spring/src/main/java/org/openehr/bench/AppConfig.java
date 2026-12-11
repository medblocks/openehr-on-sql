package org.openehr.bench;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

import javax.sql.DataSource;
import java.io.IOException;
import java.net.URI;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;

@Configuration
public class AppConfig {
    private static final Logger log = LoggerFactory.getLogger(AppConfig.class);

    @Bean
    public DataSource dataSource() {
        String rawUrl = System.getenv().getOrDefault("DATABASE_URL", "postgresql://bench:bench@sql-db:5432/bench");
        int maxConns = Integer.parseInt(System.getenv().getOrDefault("DB_MAX_CONNS", "32"));

        URI uri = URI.create(rawUrl);
        String host = uri.getHost();
        int port = uri.getPort() > 0 ? uri.getPort() : 5432;
        String db = uri.getPath().startsWith("/") ? uri.getPath().substring(1) : uri.getPath();
        String userInfo = uri.getUserInfo() != null ? uri.getUserInfo() : "bench:bench";
        String[] creds = userInfo.split(":", 2);
        String user = creds[0];
        String pass = creds.length > 1 ? creds[1] : "";

        HikariConfig cfg = new HikariConfig();
        cfg.setJdbcUrl("jdbc:postgresql://" + host + ":" + port + "/" + db);
        cfg.setUsername(user);
        cfg.setPassword(pass);
        cfg.setMaximumPoolSize(maxConns);
        cfg.setMinimumIdle(Math.min(4, maxConns));
        cfg.setPoolName("bench-hikari");

        log.info("Configured HikariCP pool: {} (max_conns={})", cfg.getJdbcUrl(), maxConns);
        return new HikariDataSource(cfg);
    }

    @Bean
    public Map<String, String> benchmarkQueries(ObjectMapper mapper) throws IOException {
        String path = System.getenv().getOrDefault("QUERIES_FILE", "/app/queries.json");
        String raw = Files.readString(Path.of(path));
        Map<String, JsonNode> parsed = mapper.readValue(raw, new TypeReference<>() {});
        Map<String, String> queries = new HashMap<>();
        for (Map.Entry<String, JsonNode> entry : parsed.entrySet()) {
            // Convert PostgreSQL $1 positional parameter to JDBC ? placeholder
            String sql = entry.getValue().get("sql").asText().replace("$1", "?");
            queries.put(entry.getKey(), sql);
        }
        return Collections.unmodifiableMap(queries);
    }
}
