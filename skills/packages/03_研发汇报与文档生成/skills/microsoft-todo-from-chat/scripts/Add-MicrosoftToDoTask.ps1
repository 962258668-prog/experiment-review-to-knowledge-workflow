param(
    [Parameter(Mandatory = $true)]
    [string]$Title,

    [string]$Body = "",
    [string]$ListName = "Codex Inbox",
    [ValidateSet("low", "normal", "high")]
    [string]$Importance = "normal",
    [string]$DueDate,
    [string]$ReminderDateTime,
    [string]$TimeZone = "China Standard Time"
)

$ErrorActionPreference = "Stop"

$defaultTokenPath = "${MICROSOFT_TODO_TOKEN_PATH}"
$tokenPath = if ($env:MICROSOFT_TODO_TOKEN_PATH) { $env:MICROSOFT_TODO_TOKEN_PATH } else { $defaultTokenPath }
$clientId = "14d82eec-204b-4c2f-b7e8-296a70dab67e"

if (-not (Test-Path $tokenPath)) {
    throw "Microsoft To Do is not authorized yet. Run the setup flow first."
}

$token = Get-Content $tokenPath -Raw | ConvertFrom-Json

function Save-Token($newToken) {
    $newToken | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 $tokenPath
}

function Refresh-TokenIfNeeded {
    param($currentToken)

    if (-not $currentToken.refresh_token) {
        return $currentToken
    }

    $body = @{
        grant_type = "refresh_token"
        client_id = $clientId
        refresh_token = $currentToken.refresh_token
        scope = "https://graph.microsoft.com/Tasks.ReadWrite https://graph.microsoft.com/User.Read offline_access"
    }

    try {
        $refreshed = Invoke-RestMethod `
            -Method POST `
            -Uri "https://login.microsoftonline.com/common/oauth2/v2.0/token" `
            -Body $body `
            -ContentType "application/x-www-form-urlencoded"
        Save-Token $refreshed
        return $refreshed
    }
    catch {
        return $currentToken
    }
}

$token = Refresh-TokenIfNeeded $token

$headers = @{
    Authorization = "Bearer $($token.access_token)"
    "Content-Type" = "application/json; charset=utf-8"
}

$encodedListName = $ListName.Replace("'", "''")
$listsResponse = Invoke-RestMethod `
    -Method GET `
    -Uri "https://graph.microsoft.com/v1.0/me/todo/lists?`$filter=displayName eq '$encodedListName'" `
    -Headers $headers

$list = $listsResponse.value | Select-Object -First 1
if (-not $list) {
    $list = Invoke-RestMethod `
        -Method POST `
        -Uri "https://graph.microsoft.com/v1.0/me/todo/lists" `
        -Headers $headers `
        -Body ([System.Text.Encoding]::UTF8.GetBytes((@{ displayName = $ListName } | ConvertTo-Json)))
}

$task = @{
    title = $Title
    importance = $Importance
}

if ($Body.Trim().Length -gt 0) {
    $task.body = @{
        content = $Body
        contentType = "text"
    }
}

if ($DueDate) {
    $task.dueDateTime = @{
        dateTime = ([DateTime]::Parse($DueDate)).ToString("yyyy-MM-ddTHH:mm:ss")
        timeZone = $TimeZone
    }
}

if ($ReminderDateTime) {
    $task.isReminderOn = $true
    $task.reminderDateTime = @{
        dateTime = ([DateTime]::Parse($ReminderDateTime)).ToString("yyyy-MM-ddTHH:mm:ss")
        timeZone = $TimeZone
    }
}

$created = Invoke-RestMethod `
    -Method POST `
    -Uri "https://graph.microsoft.com/v1.0/me/todo/lists/$($list.id)/tasks" `
    -Headers $headers `
    -Body ([System.Text.Encoding]::UTF8.GetBytes(($task | ConvertTo-Json -Depth 10)))

[PSCustomObject]@{
    List = $ListName
    Title = $created.title
    Status = $created.status
    Importance = $created.importance
    Id = $created.id
}
