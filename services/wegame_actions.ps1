# Use only accessible controls on the official launcher. No coordinates or text entry.
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$rootElement = [System.Windows.Automation.AutomationElement]::RootElement
$windowScope = [System.Windows.Automation.TreeScope]::Children
$elementScope = [System.Windows.Automation.TreeScope]::Descendants
$allElements = [System.Windows.Automation.Condition]::TrueCondition
$candidates = @()
$seenWindow = $false
$manualRequired = $false
$verifiedIds = $env:LOL_VERIFIED_GAME_PIDS -split ','
$controls = @{
    '快速登录'='login'
    '一键登录'='login'
    '快捷登录'='login'
    '启动游戏'='start'
    '启动英雄联盟'='start'
    '立即启动'='start'
    '开始游戏'='start'
    '立即更新'='update'
    '更新游戏'='update'
    '继续更新'='resume'
    '继续下载'='resume'
    '恢复下载'='resume'
}
foreach ($window in $rootElement.FindAll($windowScope, $allElements)) {
    $windowData = $window.Current
    if ($windowData.IsOffscreen -or -not $windowData.IsEnabled) { continue }
    $ownerProcess = Get-Process -Id $windowData.ProcessId -ErrorAction SilentlyContinue
    if ($ownerProcess.ProcessName -notin @('wegame','client','launcher','WGLogin')) { continue }
    $owned = "$($ownerProcess.Id):game" -in $verifiedIds
    $isWeGame = "$($ownerProcess.Id):wegame" -in $verifiedIds
    if (-not ($owned -or $isWeGame)) { continue }
    $seenWindow = $true
    $elements = $window.FindAll($elementScope, $allElements)
    $buttons = @()
    $hasGame = $owned -or ($windowData.Name -match '英雄联盟(?!手游)|League of Legends')
    $isLogin = $ownerProcess.ProcessName -eq 'WGLogin' -or $windowData.Name -match '(WeGame|英雄联盟).*登录|登录.*WeGame'
    foreach ($element in $elements) {
        $item = $element.Current
        if ($item.IsOffscreen -or $item.IsPassword -or $item.ControlType -eq [System.Windows.Automation.ControlType]::Edit) { continue }
        $label = ($item.Name -replace '\s','').Trim()
        if ($label -match '安全验证|安全中心验证|扫码确认|短信验证|人机验证|输入验证码|请扫码|扫码登录|二维码登录|身份验证|异常登录') { $manualRequired = $true; continue }
        if ($label -match '^(正在更新|正在下载|正在安装|校验中|更新中|解压中|正在修复|暂停下载|暂停更新)') { 'downloading'; return }
        if ($label -in @('英雄联盟','LeagueofLegends')) {
            $selection = $null
            if ($element.TryGetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern,[ref]$selection)) {
                if ($selection.Current.IsSelected) { $hasGame = $true }
            } elseif ($item.ControlType -eq [System.Windows.Automation.ControlType]::Header) {
                $hasGame = $true
            }
        }
        if ($item.IsEnabled -and $controls.ContainsKey($label) -and $item.ControlType -eq [System.Windows.Automation.ControlType]::Button) {
            $invoker = $null
            if ($element.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern,[ref]$invoker)) {
                $buttons += [pscustomobject]@{Action=$controls[$label]; Control=$invoker}
            }
        }
    }
    foreach ($button in $buttons) {
        if (($button.Action -eq 'login' -and ($isLogin -or $owned)) -or ($button.Action -ne 'login' -and $hasGame)) {
            $candidates += $button
        }
    }
}
if ($candidates.Count -eq 1) {
    $candidate = $candidates[0]
    if ($candidate.Action -eq $env:LOL_LAUNCHER_ACTION) {
        if (Get-Process -Name 'League of Legends','LeagueClient','LeagueClientUx' -ErrorAction SilentlyContinue) { 'ambiguous'; return }
        $candidate.Control.Invoke()
        'invoked'
    } else { $candidate.Action }
} elseif ($candidates.Count -gt 1) { 'ambiguous' }
elseif ($manualRequired) { 'manual' }
elseif ($seenWindow) { 'unknown' }
else { 'none' }
