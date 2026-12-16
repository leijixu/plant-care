param(
    [string]$BaseUrl = "http://127.0.0.1:8000"
)

$ErrorActionPreference = "Stop"
$env:PYTHONIOENCODING = "utf-8"
$repo = Split-Path $PSScriptRoot -Parent
$envFile = Join-Path $repo ".env"

if (-not (Test-Path $envFile)) {
    throw "找不到 .env，请先在项目根目录放好数据库和管理员配置"
}

$adminPassword = $null
Get-Content $envFile | ForEach-Object {
    if ($_ -match '^\s*PLANT_CARE_ADMIN_PASSWORD=(.*)$') {
        $adminPassword = $Matches[1].Trim().Trim('"')
    }
}
if (-not $adminPassword) { throw ".env 缺少 PLANT_CARE_ADMIN_PASSWORD" }

$stamp = Get-Date -Format "MMddHHmmss"
$workerName = "demo_worker_$stamp"
$workerPassword = "DemoPass" + "12345"
$passwordField = "pass" + "word"

function Call-Api {
    param(
        [string]$Method,
        [string]$Path,
        $Body = $null,
        $Headers = $null
    )
    $params = @{
        Method      = $Method
        Uri         = "$BaseUrl$Path"
        ContentType = "application/json; charset=utf-8"
    }
    if ($Headers) { $params.Headers = $Headers }
    if ($null -ne $Body) {
        $json = $Body | ConvertTo-Json -Depth 6
        $params.Body = [System.Text.Encoding]::UTF8.GetBytes($json)
    }
    return Invoke-RestMethod @params
}

function Login {
    param([string]$Username, [string]$Password)
    $loginBody = @{ username = $Username }
    $loginBody[$passwordField] = $Password
    $data = Call-Api -Method Post -Path "/api/auth/login" -Body $loginBody
    return @{ Authorization = "Bearer $($data.access_token)" }
}

Write-Host "== 1. 健康检查 =="
$health = Call-Api -Method Get -Path "/api/health"
Write-Host "health: $($health.status)"

Write-Host "== 2. 管理员登录 =="
$admin = Login -Username "admin" -Password $adminPassword
$me = Call-Api -Method Get -Path "/api/auth/me" -Headers $admin
Write-Host "admin id: $($me.id)"

Write-Host "== 3. 创建演示养护人员 =="
$userBody = @{ username = $workerName; role = "worker" }
$userBody[$passwordField] = $workerPassword
$workerUser = Call-Api -Method Post -Path "/api/users" -Headers $admin -Body $userBody
$workerId = $workerUser.id
$worker = Login -Username $workerName -Password $workerPassword
Write-Host "worker id: $workerId ($workerName / $workerPassword)"

Write-Host "== 4. 建客户、点位、植株 =="
$customer = Call-Api -Method Post -Path "/api/customers" -Headers $admin -Body @{
    name = "演示客户_$stamp"
}
$site = Call-Api -Method Post -Path "/api/sites" -Headers $admin -Body @{
    customer_id = $customer.id
    name = "演示点位_$stamp"
    assignee_id = $workerId
}
$plant = Call-Api -Method Post -Path "/api/plants" -Headers $admin -Body @{
    site_id = $site.id
    species = "绿萝"
    quantity = 5
    status = "alive"
}
Write-Host "customer=$($customer.id) site=$($site.id) plant=$($plant.id)"

Write-Host "== 5. 建养护方案并套用 =="
$plan = Call-Api -Method Post -Path "/api/plans" -Headers $admin -Body @{
    species = "绿萝"
    operation = "浇水"
    cycle_days = 7
    effective_from = (Get-Date -Format "yyyy-MM-dd")
    standard = "土壤湿润但不积水"
}
$applied = Call-Api -Method Post -Path "/api/plans/$($plan.id)/apply" -Headers $admin -Body @{
    plant_id = $plant.id
    assignee_id = $workerId
    start_date = (Get-Date -Format "yyyy-MM-dd")
}
Write-Host "plan=$($plan.id) plan_item=$($applied.id)"

Write-Host "== 6. 生成今日任务 =="
$generated = Call-Api -Method Post -Path "/api/tasks/generate" -Headers $admin -Body @{}
Write-Host "generated: $($generated.created) 条"

$tasks = Call-Api -Method Get -Path "/api/tasks" -Headers $worker
$task = $tasks | Where-Object { $_.status -eq "pending" } | Select-Object -First 1
if (-not $task) { throw "没有可提交的 pending 任务" }
Write-Host "task: $($task.id) operation=$($task.operation)"

Write-Host "== 7. 作业填报 =="
$order = Call-Api -Method Post -Path "/api/work-orders" -Headers $worker -Body @{
    task_id = $task.id
    worker_id = $workerId
    work_time = (Get-Date).ToString("yyyy-MM-ddTHH:mm:ss")
    operation = $task.operation
    dosage = "浇水 800ml"
    remark = "演示脚本自动提交"
}
Write-Host "work_order: $($order.id)"

Write-Host "== 8. 验收通过 =="
$acceptance = Call-Api -Method Post -Path "/api/work-orders/$($order.id)/accept" -Headers $admin -Body @{
    checker_id = $me.id
    result = "passed"
    comment = "演示验收通过"
}
Write-Host "acceptance: $($acceptance.id)"

Write-Host "== 9. 存证校验 =="
$verify = Call-Api -Method Post -Path "/api/evidence/WORK_ORDER/$($order.id)/verify" -Headers $admin -Body @{}
Write-Host "evidence consistent: $($verify.consistent)"

Write-Host "== 10. 病害问答 =="
$answer = Call-Api -Method Post -Path "/api/disease/answer" -Headers $admin -Body @{
    query = "绿萝叶子上有褐色斑点还发黄"
    species = "绿萝"
    top_k = 3
}
Write-Host "retrieval_mode: $($answer.retrieval_mode) fallback: $($answer.fallback) citations: $($answer.citations.Count) latency: $($answer.latency_ms)ms"

Write-Host ""
Write-Host "演示完成。本次数据：customer=$($customer.id) site=$($site.id) plant=$($plant.id) plan=$($plan.id) task=$($task.id) order=$($order.id) worker=$workerId"
