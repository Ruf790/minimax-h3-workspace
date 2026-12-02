param([switch]$CheckOnly)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

function Run-Git {
    & git @args
    if ($LASTEXITCODE -ne 0) {
        throw "Git завершился с ошибкой ($LASTEXITCODE): git $($args -join ' ')"
    }
}

$version = '2.7.0'
$tag = "v$version"
$repository = 'https://github.com/Yuliya1310/minimax-h3-workspace'
$installer = (Resolve-Path -LiteralPath 'app/build/output_2.7.0/Minimax.H3.Workspace-Setup.exe').Path
$notes = (Resolve-Path -LiteralPath 'docs/release-2.7.0.md').Path
$files = @(
    'app/version.py', 'app/build/h3studio.iss', 'app/build/h3studio.spec',
    'app/agent.py', 'app/catalog.py', 'app/server.py', 'app/ui/index.html',
    'app/v2p.py', 'app/workflows.py', 'app/iconpost.py',
    'app/mossimg.py', 'app/moss_prompts.py', 'app/skills/moss-image/SKILL.md',
    '.github/workflows/release.yml', 'requirements.txt', 'docs/release-2.7.0.md',
    'release-2.7.0.ps1', 'release-2.7.0.cmd'
)

if ((Run-Git branch --show-current) -ne 'main') { throw 'Откройте ветку main.' }
if ((Run-Git remote get-url --push origin) -ne "$repository.git") { throw 'Проверьте адрес origin.' }
if ((Get-Item -LiteralPath $installer).VersionInfo.ProductVersion.Trim() -ne $version) {
    throw 'Версия EXE не совпадает с номером релиза.'
}
if ((Get-Content -LiteralPath 'app/version.py' -Raw) -notmatch 'APP_VERSION\s*=\s*"2\.7\.0"') {
    throw 'Проверьте номер версии в исходниках.'
}
foreach ($file in $files) {
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "Не найден файл: $file" }
}
$staged = @(Run-Git -c core.quotepath=false diff --cached --name-only)
$unrelated = @($staged | Where-Object { $_ -notin $files })
if ($unrelated.Count) { throw "В индексе есть посторонние файлы: $($unrelated -join ', ')" }

if ($CheckOnly) {
    Write-Host "Локальная проверка $tag пройдена."
    exit 0
}

$remoteTag = @(Run-Git ls-remote --tags origin "refs/tags/$tag")
if ($remoteTag.Count) { throw "Тег $tag уже есть на GitHub. Откройте страницу этого релиза." }

$localTag = @(Run-Git tag --list $tag)
if ($localTag.Count) {
    if ((Run-Git rev-list -n 1 $tag) -ne (Run-Git rev-parse HEAD)) {
        throw "Локальный тег $tag указывает на другой коммит."
    }
    if (@(Run-Git status --porcelain -- @files).Count) {
        throw "После создания тега $tag файлы релиза изменились. Проверьте изменения."
    }
} else {
    Run-Git add -- @files
    if (@(Run-Git diff --cached --name-only).Count) {
        Run-Git commit -m "Release 2.7.0: guided setup, MOSS-Image and editor improvements"
    }
    Run-Git tag $tag
}

Run-Git push --atomic origin 'HEAD:refs/heads/main' "refs/tags/$tag"
Start-Process "$repository/releases/new?tag=$tag&title=Minimax%20H3%20Workspace%20$version"
Start-Process explorer.exe -ArgumentList ('/select,"' + $installer + '"')
Start-Process notepad.exe -ArgumentList ('"' + $notes + '"')
Write-Host "Открыта форма релиза $tag. Добавьте установщик и описание, затем опубликуйте релиз."
