#requires -Version 5.1
<#
MiniMax H3 Motion Director - Mixed R2V 完整版安装脚本
默认安装位置：
E:\Programs\ComfyUImodels\custom_nodes\ComfyUI-MiniMax-H3-Motion-Director

会备份当前活动插件目录；绝不覆盖/删除 .disabled 原版备份；
不升级 Python、PyTorch、CUDA、ComfyUI，不修改模型目录。
#>
[CmdletBinding()]
param(
    [string]$PluginDir = "E:\Programs\ComfyUImodels\custom_nodes\ComfyUI-MiniMax-H3-Motion-Director",
    [string]$PackageZip = ""
)

$ErrorActionPreference = "Stop"
$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$TempRoot = Join-Path $env:TEMP ("MiniMaxH3_MixedR2V_Install_" + [guid]::NewGuid().ToString("N"))
$SourceDir = $null
$CreatedTemp = $false
$BackupDir = $null
$MovedCurrentPlugin = $false

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host ("========== " + $Message + " ==========") -ForegroundColor Cyan
}

function Find-PluginSource([string]$Root) {
    if (-not (Test-Path -LiteralPath $Root -PathType Container)) { return $null }

    $Direct = Join-Path $Root "ComfyUI-MiniMax-H3-Motion-Director"
    if (
        (Test-Path -LiteralPath (Join-Path $Direct "director\anchor_ladder.py")) -and
        (Test-Path -LiteralPath (Join-Path $Direct "nodes\conditioning.py"))
    ) { return $Direct }

    if (
        (Test-Path -LiteralPath (Join-Path $Root "director\anchor_ladder.py")) -and
        (Test-Path -LiteralPath (Join-Path $Root "nodes\conditioning.py"))
    ) { return $Root }

    $Nested = Get-ChildItem -LiteralPath $Root -Directory -Recurse -ErrorAction SilentlyContinue |
        Where-Object {
            (Test-Path -LiteralPath (Join-Path $_.FullName "director\anchor_ladder.py")) -and
            (Test-Path -LiteralPath (Join-Path $_.FullName "nodes\conditioning.py"))
        } | Select-Object -First 1

    if ($Nested) { return $Nested.FullName }
    return $null
}

try {
    Write-Step "0/6 检查安装前状态"
    Write-Host "目标插件目录：$PluginDir"
    Write-Host "安装脚本目录：$ScriptRoot"

    $DisabledDir = "$PluginDir.disabled"
    $DisabledExistedBefore = Test-Path -LiteralPath $DisabledDir -PathType Container
    if ($DisabledExistedBefore) {
        Write-Host ".disabled 原版备份已存在：将完整保留，不会覆盖或删除。" -ForegroundColor Green
    } else {
        Write-Host "未检测到 .disabled；脚本不会擅自创建或覆盖它。" -ForegroundColor Yellow
    }

    $SourceDir = Find-PluginSource $ScriptRoot

    if (-not $SourceDir -and $PackageZip) {
        if (-not (Test-Path -LiteralPath $PackageZip -PathType Leaf)) {
            throw "找不到安装包 ZIP：$PackageZip"
        }
        New-Item -ItemType Directory -Path $TempRoot -Force | Out-Null
        $CreatedTemp = $true
        Write-Host "正在解压安装包：$PackageZip"
        Expand-Archive -LiteralPath $PackageZip -DestinationPath $TempRoot -Force
        $SourceDir = Find-PluginSource $TempRoot
    }

    if (-not $SourceDir) {
        throw @"
无法定位插件源码目录。
请先解压完整安装包，再运行其中的 Install_Mixed_R2V.ps1。
或者通过 -PackageZip 参数指定 ZIP 文件路径。
"@
    }

    Write-Host "已定位插件源码：$SourceDir" -ForegroundColor Green

    $RequiredFiles = @(
        "__init__.py",
        "director\anchor_ladder.py",
        "director\anchor_routes.py",
        "director\mixed_frame_routes.py",
        "director\mixed_plan.py",
        "nodes\conditioning.py",
        "web\js\minimax_anchor_strip.mjs",
        "web\js\minimax_anchor_api.mjs",
        "web\js\minimax_mixed_native_inputs.mjs"
    )
    foreach ($RelativeFile in $RequiredFiles) {
        if (-not (Test-Path -LiteralPath (Join-Path $SourceDir $RelativeFile) -PathType Leaf)) {
            throw "安装包缺少关键文件：$RelativeFile"
        }
    }
    Write-Host "安装包关键文件检查通过。" -ForegroundColor Green

    # 如果脚本直接从当前活动插件目录运行，先复制到临时目录，
    # 避免后续 Move-Item 备份活动目录时把安装源一起移走。
    $ResolvedSource = [System.IO.Path]::GetFullPath($SourceDir).TrimEnd([char[]]@([char]92, [char]47))
    $ResolvedPlugin = [System.IO.Path]::GetFullPath($PluginDir).TrimEnd("\", "/")
    $SourceIsInsidePlugin = (
        $ResolvedSource.Equals($ResolvedPlugin, [System.StringComparison]::OrdinalIgnoreCase) -or
        $ResolvedSource.StartsWith(
            $ResolvedPlugin + [System.IO.Path]::DirectorySeparatorChar,
            [System.StringComparison]::OrdinalIgnoreCase
        )
    )
    if ($SourceIsInsidePlugin) {
        if (-not (Test-Path -LiteralPath $TempRoot -PathType Container)) {
            New-Item -ItemType Directory -Path $TempRoot -Force | Out-Null
            $CreatedTemp = $true
        }
        $StagedSource = Join-Path $TempRoot "staged_plugin_source"
        New-Item -ItemType Directory -Path $StagedSource -Force | Out-Null
        Get-ChildItem -LiteralPath $SourceDir -Force |
            Copy-Item -Destination $StagedSource -Recurse -Force
        $SourceDir = $StagedSource
        Write-Host "安装源位于活动插件目录内，已先暂存到：$SourceDir" -ForegroundColor Yellow
    }

    Write-Step "1/6 检查 ComfyUI 是否已关闭"
    Write-Host "请确认 ComfyUI Desktop 和 ComfyUI 后端已经完全退出。"
    Write-Host "如果 Python 进程仍占用插件文件，备份或复制可能失败。"
    $Confirm = Read-Host "输入 YES 继续安装"
    if ($Confirm -cne "YES") { throw "用户取消安装。" }

    Write-Step "2/6 创建安装目录"
    $ParentDir = Split-Path -Parent $PluginDir
    if (-not (Test-Path -LiteralPath $ParentDir -PathType Container)) {
        New-Item -ItemType Directory -Path $ParentDir -Force | Out-Null
    }

    Write-Step "3/6 备份当前活动插件"
    if (Test-Path -LiteralPath $PluginDir -PathType Container) {
        $Stamp = Get-Date -Format "yyyyMMdd_HHmmss"
        $BackupDir = $PluginDir + ".pre_mixed_r2v_" + $Stamp + ".disabled"
        $Suffix = 1
        while (Test-Path -LiteralPath $BackupDir) {
            $BackupDir = $PluginDir + ".pre_mixed_r2v_" + $Stamp + "_" + $Suffix + ".disabled"
            $Suffix++
        }
        Write-Host "当前活动插件将备份到：$BackupDir"
        Move-Item -LiteralPath $PluginDir -Destination $BackupDir
        $MovedCurrentPlugin = $true
    } else {
        Write-Host "目标活动插件目录不存在，跳过旧目录备份。"
    }

    Write-Step "4/6 安装新插件"
    try {
        New-Item -ItemType Directory -Path $PluginDir -Force | Out-Null
        Get-ChildItem -LiteralPath $SourceDir -Force |
            Copy-Item -Destination $PluginDir -Recurse -Force

        foreach ($RelativeFile in $RequiredFiles) {
            if (-not (Test-Path -LiteralPath (Join-Path $PluginDir $RelativeFile) -PathType Leaf)) {
                throw "安装后校验失败，缺少文件：$RelativeFile"
            }
        }
        Write-Host "新插件文件复制和关键文件校验通过。" -ForegroundColor Green
    } catch {
        Write-Host "新插件安装失败，正在恢复旧活动插件目录……" -ForegroundColor Red
        if (Test-Path -LiteralPath $PluginDir -PathType Container) {
            Remove-Item -LiteralPath $PluginDir -Recurse -Force
        }
        if ($MovedCurrentPlugin -and $BackupDir -and (Test-Path -LiteralPath $BackupDir -PathType Container)) {
            Move-Item -LiteralPath $BackupDir -Destination $PluginDir
            $MovedCurrentPlugin = $false
            Write-Host "旧活动插件已恢复。" -ForegroundColor Yellow
        }
        throw
    }

    Write-Step "5/6 验证原版备份未被触碰"
    $DisabledExistsAfter = Test-Path -LiteralPath $DisabledDir -PathType Container
    if ($DisabledExistedBefore -and -not $DisabledExistsAfter) {
        throw "严重错误：检测到 .disabled 原版备份消失。请勿启动 ComfyUI。"
    }
    if ($DisabledExistedBefore) {
        Write-Host ".disabled 原版备份仍然存在，未被覆盖或删除。" -ForegroundColor Green
    }

    Write-Step "6/6 安装完成"
    Write-Host "新插件目录：$PluginDir" -ForegroundColor Green
    if ($BackupDir -and (Test-Path -LiteralPath $BackupDir -PathType Container)) {
        Write-Host "旧活动插件备份：$BackupDir" -ForegroundColor Green
    }
    Write-Host "没有升级或修改 Python / PyTorch / CUDA / ComfyUI。"
    Write-Host "没有移动或修改任何模型文件。"
    Write-Host "现在可以重新启动 ComfyUI。"
    Write-Host "首次使用建议先做 5 秒 Mixed R2V 小测试。"
}
finally {
    if ($CreatedTemp -and (Test-Path -LiteralPath $TempRoot -PathType Container)) {
        Remove-Item -LiteralPath $TempRoot -Recurse -Force -ErrorAction SilentlyContinue
    }
}
