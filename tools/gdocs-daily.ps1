# Daily 9 AM run (Windows Task Scheduler task "Ramayanam Google Docs sync").
# Runs Claude Code headless with tools/gdocs-daily.md; the log goes to %LOCALAPPDATA%\ramayanam-sync\.
$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
# An API key would override the claude.ai login, and the Google connectors only come with the login.
Remove-Item Env:ANTHROPIC_API_KEY -ErrorAction SilentlyContinue
$env:PYTHONIOENCODING = 'utf8'
$logDir = Join-Path $env:LOCALAPPDATA 'ramayanam-sync'
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir ((Get-Date -Format 'yyyy-MM-dd') + '.log')
$prompt = Get-Content -Raw -Encoding UTF8 (Join-Path $PSScriptRoot 'gdocs-daily.md')
$tools = @(
  'Read', 'Write', 'Edit', 'Glob', 'Grep',
  'Bash(python *)', 'Bash(node *)', 'Bash(git *)', 'Bash(cat *)', 'Bash(ls *)', 'Bash(export *)',
  'mcp__claude_ai_Google_Drive__download_file_content', 'mcp__claude_ai_Google_Drive__list_file_revisions',
  'mcp__claude_ai_Google_Drive__get_file_metadata', 'mcp__claude_ai_Google_Docs__read_doc', 'mcp__claude_ai_Google_Docs__update_doc'
)
"=== $(Get-Date -Format s) start" | Out-File -Append -Encoding utf8 $log
& claude -p $prompt --allowedTools $tools 2>&1 | Out-File -Append -Encoding utf8 $log
"=== $(Get-Date -Format s) end (exit $LASTEXITCODE)" | Out-File -Append -Encoding utf8 $log
