namespace RagAuth.Infrastructure.Mongo;

/// <summary>Bound from configuration key "Mongo" -- see RagAuth.Api/appsettings.json and
/// Program.cs. `ConnectionString`/`DatabaseName` must point at the exact same instance/db as
/// FastAPI's MONGO_URI/MONGO_DB_NAME (backend/core/config.py) -- see the root README.</summary>
public class MongoDbOptions
{
    // 27018, not Mongo's default 27017 -- this dev machine has a pre-existing, unrelated native
    // mongod.exe Windows service already on 27017; see backend/core/config.py's longer comment
    // on the same collision for the full story.
    public string ConnectionString { get; set; } = "mongodb://localhost:27018";
    public string DatabaseName { get; set; } = "rag_app";
}
