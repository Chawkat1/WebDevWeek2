namespace RagAuth.Api;

/// <summary>Bound from configuration key "Google". ClientId/ClientSecret come from a Google
/// Cloud Console OAuth app registration -- this repo ships only placeholder defaults (see
/// appsettings.Development.json's comment and the root README's "Google OAuth setup" section)
/// since creating that registration requires the project owner's own Google account, not
/// something this service can do for itself.</summary>
public class GoogleAuthOptions
{
    public string ClientId { get; set; } =  "PASTE_YOUR_CLIENT_ID_HERE";
    public string ClientSecret { get; set; } =  "PASTE_YOUR_CLIENT_SECRET_HERE";
}

public class FrontendOptions
{
    /// <summary>Where the browser is sent after a successful Google login, with the access
    /// token appended as a URL fragment (`#access_token=...`) -- fragments are never sent to
    /// any server on subsequent requests, only readable by frontend JS, which is why this is
    /// used instead of a query string. See src/lib/auth-client.ts's module-init code for the
    /// frontend side of this handoff.</summary>
    public string CallbackUrl { get; set; } = "https://localhost:5173/";
}
