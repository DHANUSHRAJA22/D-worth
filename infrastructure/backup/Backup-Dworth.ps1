[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'Low')]
param()

Set-StrictMode -Version Latest

$script:FailureCode = 'unexpected_error'
$script:TemporaryArchivePath = $null
$script:PriorEnvironment = @{}

function Stop-Backup {
    param([Parameter(Mandatory = $true)][string]$Code)

    $script:FailureCode = $Code
    throw [System.InvalidOperationException]::new('Backup precondition or operation failed.')
}

function Get-ConfiguredPath {
    param(
        [Parameter(Mandatory = $true)][string]$EnvironmentName,
        [string]$DefaultValue,
        [switch]$Required
    )

    $value = [Environment]::GetEnvironmentVariable($EnvironmentName, 'Process')
    if ([string]::IsNullOrWhiteSpace($value)) {
        $value = $DefaultValue
    }
    if ([string]::IsNullOrWhiteSpace($value)) {
        if ($Required) {
            Stop-Backup "$($EnvironmentName.ToLowerInvariant())_missing"
        }
        return $null
    }

    $expanded = [Environment]::ExpandEnvironmentVariables($value.Trim())
    if ($expanded -match '%[^%]+%') {
        Stop-Backup "$($EnvironmentName.ToLowerInvariant())_invalid"
    }
    return [System.IO.Path]::GetFullPath($expanded)
}

function Get-LocalIdentity {
    if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
        Stop-Backup 'windows_required_for_acl_validation'
    }

    try {
        $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
        return $identity.User
    }
    catch {
        Stop-Backup 'current_user_unavailable'
    }
}

function Get-TrustedSidSet {
    param([Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$CurrentUserSid)

    $trusted = New-Object 'System.Collections.Generic.HashSet[string]' ([System.StringComparer]::OrdinalIgnoreCase)
    [void]$trusted.Add($CurrentUserSid.Value)
    [void]$trusted.Add('S-1-5-18')       # Local System
    [void]$trusted.Add('S-1-5-32-544')  # Local Administrators
    return ,$trusted
}

function Assert-RestrictedAcl {
    param(
        [Parameter(Mandatory = $true)][string]$LiteralPath,
        [Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$CurrentUserSid,
        [Parameter(Mandatory = $true)][switch]$Directory
    )

    try {
        $acl = Get-Acl -LiteralPath $LiteralPath -ErrorAction Stop
        $ownerSid = $acl.GetOwner([System.Security.Principal.SecurityIdentifier]).Value
        if ($ownerSid -ne $CurrentUserSid.Value) {
            Stop-Backup 'protected_path_owner_invalid'
        }

        $trusted = Get-TrustedSidSet -CurrentUserSid $CurrentUserSid
        $currentUserHasRequiredAccess = $false
        foreach ($rule in $acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])) {
            if ($rule.AccessControlType -ne [System.Security.AccessControl.AccessControlType]::Allow) {
                continue
            }

            $sid = $rule.IdentityReference.Value
            if (-not $trusted.Contains($sid)) {
                Stop-Backup 'protected_path_acl_too_broad'
            }
            if ($sid -eq $CurrentUserSid.Value) {
                $rights = [int]$rule.FileSystemRights
                if ($Directory) {
                    $requiredRights = [int][System.Security.AccessControl.FileSystemRights]::FullControl
                }
                else {
                    $requiredRights = [int][System.Security.AccessControl.FileSystemRights]::ReadData
                }
                if (($rights -band $requiredRights) -eq $requiredRights) {
                    $currentUserHasRequiredAccess = $true
                }
            }
        }
        if (-not $currentUserHasRequiredAccess) {
            Stop-Backup 'protected_path_user_access_missing'
        }
    }
    catch {
        if ($script:FailureCode -ne 'unexpected_error') {
            throw
        }
        Stop-Backup 'protected_path_acl_unavailable'
    }
}

function Protect-NewBackupDirectory {
    param(
        [Parameter(Mandatory = $true)][string]$LiteralPath,
        [Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$CurrentUserSid
    )

    try {
        $security = [System.Security.AccessControl.DirectorySecurity]::new()
        $security.SetAccessRuleProtection($true, $false)
        $security.SetOwner($CurrentUserSid)
        $inheritance = [System.Security.AccessControl.InheritanceFlags]::ContainerInherit -bor [System.Security.AccessControl.InheritanceFlags]::ObjectInherit
        $propagation = [System.Security.AccessControl.PropagationFlags]::None
        $allow = [System.Security.AccessControl.AccessControlType]::Allow
        $fullControl = [System.Security.AccessControl.FileSystemRights]::FullControl
        foreach ($sidValue in @($CurrentUserSid.Value, 'S-1-5-18', 'S-1-5-32-544')) {
            $sid = [System.Security.Principal.SecurityIdentifier]::new($sidValue)
            $rule = [System.Security.AccessControl.FileSystemAccessRule]::new($sid, $fullControl, $inheritance, $propagation, $allow)
            [void]$security.AddAccessRule($rule)
        }
        Set-Acl -LiteralPath $LiteralPath -AclObject $security -ErrorAction Stop
    }
    catch {
        Stop-Backup 'backup_directory_protection_failed'
    }
}

function Get-RepositoryRoot {
    $infrastructureDirectory = Split-Path -Parent $PSScriptRoot
    return [System.IO.Path]::GetFullPath((Split-Path -Parent $infrastructureDirectory))
}

function Assert-BackupPathOutsideRepository {
    param([Parameter(Mandatory = $true)][string]$Path)

    $repo = (Get-RepositoryRoot).TrimEnd([System.IO.Path]::DirectorySeparatorChar, [System.IO.Path]::AltDirectorySeparatorChar)
    $candidate = $Path.TrimEnd([System.IO.Path]::DirectorySeparatorChar, [System.IO.Path]::AltDirectorySeparatorChar)
    $prefix = $repo + [System.IO.Path]::DirectorySeparatorChar
    if ($candidate.Equals($repo, [System.StringComparison]::OrdinalIgnoreCase) -or
        $candidate.StartsWith($prefix, [System.StringComparison]::OrdinalIgnoreCase)) {
        Stop-Backup 'backup_directory_must_be_outside_repository'
    }
    if ($candidate.StartsWith('\\', [System.StringComparison]::OrdinalIgnoreCase)) {
        Stop-Backup 'backup_directory_must_be_local'
    }

    try {
        $root = [System.IO.Path]::GetPathRoot($candidate)
        if ([string]::IsNullOrWhiteSpace($root)) {
            Stop-Backup 'backup_directory_invalid'
        }
        $drive = [System.IO.DriveInfo]::new($root)
        if ($drive.DriveType -ne [System.IO.DriveType]::Fixed -and $drive.DriveType -ne [System.IO.DriveType]::Removable) {
            Stop-Backup 'backup_directory_must_be_local'
        }
    }
    catch {
        if ($script:FailureCode -ne 'unexpected_error') {
            throw
        }
        Stop-Backup 'backup_directory_invalid'
    }
}

function Ensure-BackupDirectory {
    param(
        [Parameter(Mandatory = $true)][string]$Path,
        [Parameter(Mandatory = $true)][System.Security.Principal.SecurityIdentifier]$CurrentUserSid
    )

    if (-not (Test-Path -LiteralPath $Path -PathType Container)) {
        try {
            [void](New-Item -ItemType Directory -Path $Path -Force -ErrorAction Stop)
        }
        catch {
            Stop-Backup 'backup_directory_create_failed'
        }
        Protect-NewBackupDirectory -LiteralPath $Path -CurrentUserSid $CurrentUserSid
    }

    try {
        $resolvedPath = (Resolve-Path -LiteralPath $Path -ErrorAction Stop).ProviderPath
        $resolvedPath = [System.IO.Path]::GetFullPath($resolvedPath)
    }
    catch {
        Stop-Backup 'backup_directory_unavailable'
    }
    Assert-BackupPathOutsideRepository -Path $resolvedPath
    Assert-RestrictedAcl -LiteralPath $resolvedPath -CurrentUserSid $CurrentUserSid -Directory
    return $resolvedPath
}

function Get-PgDumpPath {
    $configuredBin = [Environment]::GetEnvironmentVariable('DWORTH_PG_BIN_DIR', 'Process')
    if (-not [string]::IsNullOrWhiteSpace($configuredBin)) {
        try {
            $binDirectory = [System.IO.Path]::GetFullPath([Environment]::ExpandEnvironmentVariables($configuredBin.Trim()))
        }
        catch {
            Stop-Backup 'postgresql_bin_directory_invalid'
        }
        if (-not (Test-Path -LiteralPath $binDirectory -PathType Container)) {
            Stop-Backup 'postgresql_bin_directory_invalid'
        }
        $candidate = Join-Path $binDirectory 'pg_dump.exe'
        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            Stop-Backup 'pg_dump_missing'
        }
        return $candidate
    }

    $command = Get-Command 'pg_dump.exe' -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $command) {
        $command = Get-Command 'pg_dump' -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    }
    if (-not $command) {
        Stop-Backup 'pg_dump_missing'
    }
    return $command.Source
}

function Assert-PgDump17 {
    param([Parameter(Mandatory = $true)][string]$Executable)

    try {
        $output = @(& $Executable '--version' 2>&1)
        $exitCode = $LASTEXITCODE
    }
    catch {
        Stop-Backup 'pg_dump_unavailable'
    }
    if ($exitCode -ne 0 -or $output.Count -ne 1) {
        Stop-Backup 'pg_dump_version_check_failed'
    }

    $versionLine = [string]$output[0]
    if ($versionLine -notmatch '^pg_dump \(PostgreSQL\) (17\.\d+(?:\.\d+)?)$') {
        Stop-Backup 'pg_dump_17_required'
    }
    return $Matches[1]
}

function Get-PgServiceFile {
    $configuredPath = [Environment]::GetEnvironmentVariable('DWORTH_PG_SERVICE_FILE', 'Process')
    if ([string]::IsNullOrWhiteSpace($configuredPath)) {
        if ([string]::IsNullOrWhiteSpace($env:APPDATA)) {
            Stop-Backup 'postgresql_service_file_missing'
        }
        $configuredPath = Join-Path (Join-Path $env:APPDATA 'postgresql') '.pg_service.conf'
    }
    try {
        $path = [System.IO.Path]::GetFullPath([Environment]::ExpandEnvironmentVariables($configuredPath.Trim()))
    }
    catch {
        Stop-Backup 'postgresql_service_file_invalid'
    }
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        Stop-Backup 'postgresql_service_file_missing'
    }
    return $path
}

function Assert-PgService {
    param(
        [Parameter(Mandatory = $true)][string]$ServiceFile,
        [Parameter(Mandatory = $true)][string]$ServiceName
    )

    if ($ServiceName -notmatch '^[A-Za-z0-9_.-]+$') {
        Stop-Backup 'postgresql_service_name_invalid'
    }
    try {
        $lines = [System.IO.File]::ReadAllLines($ServiceFile)
    }
    catch {
        Stop-Backup 'postgresql_service_file_unreadable'
    }

    $sectionName = '[' + $ServiceName + ']'
    $sectionCount = 0
    $inside = $false
    $hasUser = $false
    $hasDatabase = $false
    $connectionHosts = New-Object 'System.Collections.Generic.List[string]'
    foreach ($line in $lines) {
        $trimmed = $line.Trim()
        if ($trimmed.Length -eq 0 -or $trimmed.StartsWith('#') -or $trimmed.StartsWith(';')) {
            continue
        }
        if ($trimmed -match '^\[([^\]]+)\]$') {
            $inside = ($trimmed -ceq $sectionName)
            if ($inside) {
                $sectionCount++
            }
            continue
        }
        if (-not $inside -or $trimmed -notmatch '^([A-Za-z][A-Za-z0-9_]*)\s*=\s*(.*)$') {
            continue
        }
        $key = $Matches[1].ToLowerInvariant()
        $value = $Matches[2].Trim().Trim('"').Trim("'")
        if ($key -eq 'password') {
            Stop-Backup 'postgresql_service_must_not_contain_password'
        }
        if ($key -eq 'user') { $hasUser = $true }
        if ($key -eq 'dbname') { $hasDatabase = $true }
        if ($key -eq 'host' -or $key -eq 'hostaddr') { [void]$connectionHosts.Add($value) }
    }
    if ($sectionCount -ne 1) {
        Stop-Backup 'postgresql_service_alias_missing_or_ambiguous'
    }
    if (-not $hasUser -or -not $hasDatabase -or $connectionHosts.Count -eq 0) {
        Stop-Backup 'postgresql_service_alias_incomplete'
    }
    foreach ($hostValue in $connectionHosts) {
        foreach ($host in $hostValue.Split(',')) {
            if ($host.Trim() -notin @('localhost', '127.0.0.1', '::1')) {
                Stop-Backup 'postgresql_service_must_target_localhost'
            }
        }
    }
}

function Write-JsonResult {
    param([Parameter(Mandatory = $true)][object]$Result)
    [Console]::Out.WriteLine(($Result | ConvertTo-Json -Compress))
}

try {
    $currentUserSid = Get-LocalIdentity

    $serviceName = [Environment]::GetEnvironmentVariable('DWORTH_PG_SERVICE', 'Process')
    if ([string]::IsNullOrWhiteSpace($serviceName)) {
        $serviceName = 'dworth_backup'
    }
    $serviceName = $serviceName.Trim()
    $serviceFile = Get-PgServiceFile
    Assert-PgService -ServiceFile $serviceFile -ServiceName $serviceName

    $passFile = Get-ConfiguredPath -EnvironmentName 'DWORTH_PGPASS_FILE' -Required
    if (-not (Test-Path -LiteralPath $passFile -PathType Leaf)) {
        Stop-Backup 'pgpass_file_missing'
    }
    Assert-RestrictedAcl -LiteralPath $passFile -CurrentUserSid $currentUserSid -Directory:$false

    $backupRoot = if ([string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) { $null } else { Join-Path $env:LOCALAPPDATA 'D-worth\backups' }
    $configuredBackupDirectory = [Environment]::GetEnvironmentVariable('DWORTH_BACKUP_DIR', 'Process')
    if ([string]::IsNullOrWhiteSpace($configuredBackupDirectory)) {
        if ([string]::IsNullOrWhiteSpace($backupRoot)) {
            Stop-Backup 'local_appdata_unavailable'
        }
        $configuredBackupDirectory = $backupRoot
    }
    $backupDirectory = Get-ConfiguredPath -EnvironmentName 'DWORTH_BACKUP_DIR' -DefaultValue $configuredBackupDirectory
    Assert-BackupPathOutsideRepository -Path $backupDirectory

    $pgDump = Get-PgDumpPath
    $pgDumpVersion = Assert-PgDump17 -Executable $pgDump

    $timestamp = [DateTime]::UtcNow
    $archiveName = 'dworth_{0}.dump' -f $timestamp.ToString("yyyyMMdd'T'HHmmssfff'Z'", [Globalization.CultureInfo]::InvariantCulture)
    $archivePath = Join-Path $backupDirectory $archiveName

    if ($WhatIfPreference) {
        Write-JsonResult ([ordered]@{
            status = 'what_if'
            archive_path = $archivePath
            pg_dump_version = $pgDumpVersion
            service = $serviceName
            retention_days = 14
        })
        return
    }

    if (-not $PSCmdlet.ShouldProcess($archivePath, 'Create a full custom-format database backup and prune expired D-worth archives')) {
        Write-JsonResult ([ordered]@{
            status = 'skipped'
            archive_path = $archivePath
            pg_dump_version = $pgDumpVersion
            service = $serviceName
            retention_days = 14
        })
        return
    }

    $backupDirectory = Ensure-BackupDirectory -Path $backupDirectory -CurrentUserSid $currentUserSid
    if (Test-Path -LiteralPath $archivePath) {
        Stop-Backup 'archive_name_collision'
    }
    $script:TemporaryArchivePath = Join-Path $backupDirectory ('.{0}.{1}.partial' -f $archiveName, [Guid]::NewGuid().ToString('N'))

    foreach ($variable in Get-ChildItem Env: | Where-Object { $_.Name -match '^PG' }) {
        $script:PriorEnvironment[$variable.Name] = $variable.Value
        [Environment]::SetEnvironmentVariable($variable.Name, $null, 'Process')
    }
    [Environment]::SetEnvironmentVariable('PGPASSFILE', $passFile, 'Process')
    [Environment]::SetEnvironmentVariable('PGSERVICE', $serviceName, 'Process')
    [Environment]::SetEnvironmentVariable('PGSERVICEFILE', $serviceFile, 'Process')

    $arguments = @('--format=custom', "--file=$script:TemporaryArchivePath", "--dbname=service=$serviceName", '--no-password')
    try {
        $dumpOutput = @(& $pgDump @arguments 2>&1)
        $dumpExitCode = $LASTEXITCODE
    }
    catch {
        Stop-Backup 'pg_dump_execution_failed'
    }
    if ($dumpExitCode -ne 0) {
        Stop-Backup 'pg_dump_execution_failed'
    }
    if (-not (Test-Path -LiteralPath $script:TemporaryArchivePath -PathType Leaf)) {
        Stop-Backup 'pg_dump_archive_missing'
    }
    $archiveInfo = Get-Item -LiteralPath $script:TemporaryArchivePath -ErrorAction Stop
    if ($archiveInfo.Length -le 0) {
        Stop-Backup 'pg_dump_archive_empty'
    }

    [System.IO.File]::Move($script:TemporaryArchivePath, $archivePath)
    $script:TemporaryArchivePath = $null
    Assert-RestrictedAcl -LiteralPath $archivePath -CurrentUserSid $currentUserSid -Directory:$false

    $successfulAt = [DateTime]::UtcNow
    $retentionBoundary = $successfulAt.AddDays(-14)
    $deletedCount = 0
    try {
        $expiredArchives = Get-ChildItem -LiteralPath $backupDirectory -Filter 'dworth_*.dump' -File -ErrorAction Stop |
            Where-Object { -not ($_.Attributes -band [System.IO.FileAttributes]::ReparsePoint) -and $_.LastWriteTimeUtc -lt $retentionBoundary }
        foreach ($expiredArchive in $expiredArchives) {
            Remove-Item -LiteralPath $expiredArchive.FullName -Force -ErrorAction Stop
            $deletedCount++
        }
    }
    catch {
        Stop-Backup 'retention_prune_failed'
    }

    $hash = (Get-FileHash -LiteralPath $archivePath -Algorithm SHA256 -ErrorAction Stop).Hash.ToLowerInvariant()
    $finalInfo = Get-Item -LiteralPath $archivePath -ErrorAction Stop
    Write-JsonResult ([ordered]@{
        status = 'succeeded'
        archive_path = $archivePath
        size_bytes = $finalInfo.Length
        sha256 = $hash
        created_utc = $successfulAt.ToString('o', [Globalization.CultureInfo]::InvariantCulture)
        pg_dump_version = $pgDumpVersion
        service = $serviceName
        retention_days = 14
        expired_archives_removed = $deletedCount
    })
}
catch {
    if ($script:TemporaryArchivePath -and (Test-Path -LiteralPath $script:TemporaryArchivePath -PathType Leaf)) {
        Remove-Item -LiteralPath $script:TemporaryArchivePath -Force -ErrorAction SilentlyContinue
    }
    [Console]::Error.WriteLine("D-worth backup failed [$script:FailureCode]. Sensitive command output and exception details were suppressed.")
    exit 1
}
finally {
    foreach ($variable in Get-ChildItem Env: | Where-Object { $_.Name -match '^PG' }) {
        [Environment]::SetEnvironmentVariable($variable.Name, $null, 'Process')
    }
    foreach ($name in $script:PriorEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($name, $script:PriorEnvironment[$name], 'Process')
    }
}
