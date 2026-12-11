using System.Globalization;
using System.Text.Json;
using System.Text.Json.Serialization;
using Dapper;
using Npgsql;

DefaultTypeMap.MatchNamesWithUnderscores = true;

var builder = WebApplication.CreateBuilder(args);
builder.Logging.ClearProviders();
builder.Logging.AddSimpleConsole();
builder.Logging.SetMinimumLevel(LogLevel.Warning);

var port = Environment.GetEnvironmentVariable("PORT") ?? "8000";
builder.WebHost.UseUrls($"http://0.0.0.0:{port}");

var rawDbUrl = Environment.GetEnvironmentVariable("DATABASE_URL")
    ?? "postgresql://bench:bench@sql-db:5432/bench";
var maxConns = int.TryParse(Environment.GetEnvironmentVariable("DB_MAX_CONNS"), out var mc) ? mc : 32;
var queriesPath = Environment.GetEnvironmentVariable("QUERIES_FILE") ?? "/app/queries.json";

var uri = new Uri(rawDbUrl);
var userInfo = uri.UserInfo.Split(':', 2);
var csb = new NpgsqlConnectionStringBuilder
{
    Host = uri.Host,
    Port = uri.Port > 0 ? uri.Port : 5432,
    Database = uri.AbsolutePath.TrimStart('/'),
    Username = Uri.UnescapeDataString(userInfo[0]),
    Password = userInfo.Length > 1 ? Uri.UnescapeDataString(userInfo[1]) : "",
    MaxPoolSize = maxConns,
    MinPoolSize = Math.Min(4, maxConns),
    Multiplexing = false
};

var dataSource = NpgsqlDataSource.Create(csb.ConnectionString);
builder.Services.AddSingleton(dataSource);

var rawQueries = File.ReadAllText(queriesPath);
var parsedQueries = JsonSerializer.Deserialize<Dictionary<string, QueryDef>>(rawQueries)
    ?? throw new InvalidOperationException("Failed to parse queries.json");
var queries = parsedQueries.ToDictionary(
    kv => kv.Key,
    kv => kv.Value.Sql.Replace("$1", "@ehr_id")
);

var app = builder.Build();
Console.WriteLine($"dotnet-aspnet listening on 0.0.0.0:{port} (max_conns={maxConns})");

app.MapGet("/health", async (NpgsqlDataSource ds) =>
{
    try
    {
        await using var conn = await ds.OpenConnectionAsync();
        await conn.ExecuteScalarAsync<int>("SELECT 1");
        return Results.Ok(new { status = "ok" });
    }
    catch (Exception ex)
    {
        return Results.Json(new { error = ex.Message }, statusCode: StatusCodes.Status503ServiceUnavailable);
    }
});

app.MapPut("/ehr/{ehrId}", async (string ehrId, EhrReq req, NpgsqlDataSource ds) =>
{
    try
    {
        await using var conn = await ds.OpenConnectionAsync();
        await conn.ExecuteAsync(
            "INSERT INTO ehr (ehr_id, subject_id, subject_namespace) VALUES (@ehrId, @subjectId, @subjectNamespace) ON CONFLICT (ehr_id) DO NOTHING",
            new { ehrId, subjectId = req.SubjectId, subjectNamespace = req.SubjectNamespace }
        );
        return Results.Ok(new { ehr_id = ehrId });
    }
    catch (PostgresException ex)
    {
        return Results.BadRequest(new { error = ex.MessageText });
    }
});

app.MapPost("/ehr/{ehrId}/composition", async (string ehrId, CompReq req, NpgsqlDataSource ds) =>
{
    var compId = string.IsNullOrEmpty(req.Id) ? Guid.NewGuid().ToString() : req.Id;

    try
    {
        await using var conn = await ds.OpenConnectionAsync();
        await using var tx = await conn.BeginTransactionAsync();

        await conn.ExecuteAsync(
            "INSERT INTO composition (id, ehr_id, start_time, end_time, composer_name) VALUES (@id, @ehrId, @startTime, @endTime, @composerName)",
            new
            {
                id = compId,
                ehrId,
                startTime = ParseTime(req.StartTime),
                endTime = ParseTime(req.EndTime),
                composerName = req.ComposerName
            },
            tx
        );

        if (req.BodyWeight is { } bw)
        {
            var bwId = Guid.NewGuid().ToString();
            await conn.ExecuteAsync(
                """
                INSERT INTO body_weight (id, composition_id, event_type, time, weight_magnitude, weight_units, comment, state_of_dress)
                VALUES (@id, @compId, @eventType, @time, @mag, @units, @comment, @dress)
                """,
                new
                {
                    id = bwId,
                    compId,
                    eventType = bw.EventType,
                    time = ParseTime(bw.Time),
                    mag = bw.WeightMagnitude,
                    units = bw.WeightUnits,
                    comment = bw.Comment,
                    dress = bw.StateOfDress
                },
                tx
            );

            if (bw.ConfoundingFactors is { Count: > 0 } cfs)
            {
                for (var pos = 0; pos < cfs.Count; pos++)
                {
                    await conn.ExecuteAsync(
                        """
                        INSERT INTO body_weight_confounding_factors (id, body_weight_id, position, confounding_factors)
                        VALUES (@id, @bwId, @pos, @cf)
                        """,
                        new { id = Guid.NewGuid().ToString(), bwId, pos, cf = cfs[pos] },
                        tx
                    );
                }
            }
        }

        if (req.HeightLength is { } hl)
        {
            await conn.ExecuteAsync(
                """
                INSERT INTO height_length (id, composition_id, event_type, time, height_length_magnitude, height_length_units, comment, position, confounding_factors)
                VALUES (@id, @compId, @eventType, @time, @mag, @units, @comment, @position, @cf)
                """,
                new
                {
                    id = Guid.NewGuid().ToString(),
                    compId,
                    eventType = hl.EventType,
                    time = ParseTime(hl.Time),
                    mag = hl.HeightLengthMagnitude,
                    units = hl.HeightLengthUnits,
                    comment = hl.Comment,
                    position = hl.Position,
                    cf = hl.ConfoundingFactors
                },
                tx
            );
        }

        if (req.BodyMassIndex is { } bmi)
        {
            await conn.ExecuteAsync(
                """
                INSERT INTO body_mass_index (id, composition_id, time, body_mass_index_magnitude, body_mass_index_units, clinical_interpretation, comment, confounding_factors, method, formula)
                VALUES (@id, @compId, @time, @mag, @units, @interp, @comment, @cf, @method, @formula)
                """,
                new
                {
                    id = Guid.NewGuid().ToString(),
                    compId,
                    time = ParseTime(bmi.Time),
                    mag = bmi.BodyMassIndexMagnitude,
                    units = bmi.BodyMassIndexUnits,
                    interp = bmi.ClinicalInterpretation,
                    comment = bmi.Comment,
                    cf = bmi.ConfoundingFactors,
                    method = bmi.Method,
                    formula = bmi.Formula
                },
                tx
            );
        }

        if (req.HeadCircumference is { } hc)
        {
            await conn.ExecuteAsync(
                """
                INSERT INTO head_circumference (id, composition_id, event_type, time, head_circumference_magnitude, head_circumference_units, comment)
                VALUES (@id, @compId, @eventType, @time, @mag, @units, @comment)
                """,
                new
                {
                    id = Guid.NewGuid().ToString(),
                    compId,
                    eventType = hc.EventType,
                    time = ParseTime(hc.Time),
                    mag = hc.HeadCircumferenceMagnitude,
                    units = hc.HeadCircumferenceUnits,
                    comment = hc.Comment
                },
                tx
            );
        }

        await tx.CommitAsync();
        return Results.Json(new { id = compId }, statusCode: StatusCodes.Status201Created);
    }
    catch (Exception ex) when (ex is PostgresException or FormatException)
    {
        var msg = ex is PostgresException pg ? pg.MessageText : ex.Message;
        return Results.BadRequest(new { error = msg });
    }
});

app.MapGet("/ehr/{ehrId}/chart", async (string ehrId, NpgsqlDataSource ds) =>
{
    await using var conn = await ds.OpenConnectionAsync();
    var rows = await conn.QueryAsync<ChartRow>(queries["chart_read"], new { ehr_id = ehrId });
    return Results.Ok(new { rows });
});

app.MapPost("/query/{queryId}", async (string queryId, NpgsqlDataSource ds) =>
{
    if (queryId == "chart_read" || !queries.TryGetValue(queryId, out var sql))
    {
        return Results.NotFound(new { error = "unknown query" });
    }

    await using var cmd = ds.CreateCommand(sql);
    await using var reader = await cmd.ExecuteReaderAsync();
    var cols = reader.FieldCount;
    var names = new string[cols];
    for (var i = 0; i < cols; i++) names[i] = reader.GetName(i);

    var rows = new List<Dictionary<string, object?>>();
    while (await reader.ReadAsync())
    {
        var row = new Dictionary<string, object?>(cols);
        for (var i = 0; i < cols; i++)
        {
            row[names[i]] = reader.IsDBNull(i) ? null : reader.GetValue(i);
        }
        rows.Add(row);
    }

    return Results.Ok(new { rows });
});

app.Run();

static DateTimeOffset? ParseTime(string? iso) =>
    string.IsNullOrEmpty(iso) ? null : DateTimeOffset.Parse(iso, CultureInfo.InvariantCulture);

record QueryDef([property: JsonPropertyName("sql")] string Sql);

record EhrReq(
    [property: JsonPropertyName("subject_id")] string SubjectId,
    [property: JsonPropertyName("subject_namespace")] string SubjectNamespace
);

record BodyWeightReq(
    [property: JsonPropertyName("time")] string Time,
    [property: JsonPropertyName("event_type")] string? EventType,
    [property: JsonPropertyName("weight_magnitude")] double WeightMagnitude,
    [property: JsonPropertyName("weight_units")] string WeightUnits,
    [property: JsonPropertyName("comment")] string? Comment,
    [property: JsonPropertyName("state_of_dress")] string? StateOfDress,
    [property: JsonPropertyName("confounding_factors")] List<string>? ConfoundingFactors
);

record HeightLengthReq(
    [property: JsonPropertyName("time")] string Time,
    [property: JsonPropertyName("event_type")] string? EventType,
    [property: JsonPropertyName("height_length_magnitude")] double HeightLengthMagnitude,
    [property: JsonPropertyName("height_length_units")] string HeightLengthUnits,
    [property: JsonPropertyName("comment")] string? Comment,
    [property: JsonPropertyName("position")] string? Position,
    [property: JsonPropertyName("confounding_factors")] string? ConfoundingFactors
);

record BmiReq(
    [property: JsonPropertyName("time")] string Time,
    [property: JsonPropertyName("body_mass_index_magnitude")] double BodyMassIndexMagnitude,
    [property: JsonPropertyName("body_mass_index_units")] string BodyMassIndexUnits,
    [property: JsonPropertyName("clinical_interpretation")] string? ClinicalInterpretation,
    [property: JsonPropertyName("comment")] string? Comment,
    [property: JsonPropertyName("confounding_factors")] string? ConfoundingFactors,
    [property: JsonPropertyName("method")] string? Method,
    [property: JsonPropertyName("formula")] string? Formula
);

record HeadCircReq(
    [property: JsonPropertyName("time")] string Time,
    [property: JsonPropertyName("event_type")] string? EventType,
    [property: JsonPropertyName("head_circumference_magnitude")] double? HeadCircumferenceMagnitude,
    [property: JsonPropertyName("head_circumference_units")] string? HeadCircumferenceUnits,
    [property: JsonPropertyName("comment")] string? Comment
);

record CompReq(
    [property: JsonPropertyName("id")] string? Id,
    [property: JsonPropertyName("start_time")] string StartTime,
    [property: JsonPropertyName("end_time")] string? EndTime,
    [property: JsonPropertyName("composer_name")] string ComposerName,
    [property: JsonPropertyName("body_weight")] BodyWeightReq? BodyWeight,
    [property: JsonPropertyName("height_length")] HeightLengthReq? HeightLength,
    [property: JsonPropertyName("body_mass_index")] BmiReq? BodyMassIndex,
    [property: JsonPropertyName("head_circumference")] HeadCircReq? HeadCircumference
);

record ChartRow
{
    [JsonPropertyName("composition_id")] public string CompositionId { get; init; } = "";
    [JsonPropertyName("start_time")] public DateTimeOffset StartTime { get; init; }
    [JsonPropertyName("weight_magnitude")] public double? WeightMagnitude { get; init; }
    [JsonPropertyName("weight_units")] public string? WeightUnits { get; init; }
    [JsonPropertyName("height_length_magnitude")] public double? HeightLengthMagnitude { get; init; }
    [JsonPropertyName("height_length_units")] public string? HeightLengthUnits { get; init; }
    [JsonPropertyName("body_mass_index_magnitude")] public double? BodyMassIndexMagnitude { get; init; }
    [JsonPropertyName("body_mass_index_units")] public string? BodyMassIndexUnits { get; init; }
}
