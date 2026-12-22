[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidateSet('apply', 'validate', 'remove')]
    [string]$Action = 'validate'
)

$ErrorActionPreference = 'Stop'
$Ansible.Changed = $false

Import-Module ActiveDirectory
Import-Module GroupPolicy

$domain = 'north.sevenkingdoms.local'
$domainDn = 'DC=north,DC=sevenkingdoms,DC=local'
$dcFqdn = 'winterfell.north.sevenkingdoms.local'
$gpoName = 'Kingdoms - Phase 05-06 - Legacy Admin Policy'
$gpoComment = 'Kingdoms NORTH Phase 05/06 GPP credential-discovery training fixture; intentionally unlinked.'
$accountName = 'vulnerable_admin'
$expectedPlaintext = 'Heartsbane2026'

# Microsoft Group Policy Preferences public AES key. cpassword is
# AES-256-CBC (zero IV) over UTF-16LE PKCS#7-padded plaintext, base64-encoded.
$expectedCpassword = 'K7QxMZTcQCb6tcaUt149GOpteC5vdk1m9fclrVml/zA='

$system = Get-CimInstance Win32_ComputerSystem -ErrorAction Stop
if (-not $system.PartOfDomain -or
    $system.Name -ine 'WINTERFELL' -or
    $system.Domain -ine $domain -or
    $system.DomainRole -lt 4) {
    throw 'NORTH Phase 05/06 GPP fixture requires WINTERFELL domain controller in north.sevenkingdoms.local.'
}

$adDomain = Get-ADDomain -Identity $domain -Server $dcFqdn -ErrorAction Stop
if ($adDomain.DistinguishedName -ine $domainDn) {
    throw "Unexpected NORTH domain DN: $($adDomain.DistinguishedName)"
}

$desiredXml = @'
<?xml version="1.0" encoding="utf-8"?>
<Groups clsid="{312F64D0-5034-4530-9A25-2C5E9ABD2A83}">
  <User clsid="{19014E30-2C0B-4D47-975F-53C4D116D211}" name="__ACCOUNT__" image="2" changed="2026-01-11 12:00:00" uid="{D5E6F7A8-B9C0-41E2-A3D4-E5F6A7B8C9D1}">
    <Properties action="C" newName="" fullName="" description="" cpassword="__CPASSWORD__" changeLogon="0" noChange="0" neverExpires="0" acctDisabled="0" userName="__ACCOUNT__"/>
  </User>
</Groups>
'@.Replace('__CPASSWORD__', $expectedCpassword).Replace('__ACCOUNT__', $accountName)

function Normalize-Text {
    param([string]$Text)
    if ($null -eq $Text) { return '' }
    return ($Text -replace "`r`n", "`n").TrimEnd()
}

function Get-GppGpoLinks {
    param(
        [Parameter(Mandatory = $true)][string]$GuidText,
        [Parameter(Mandatory = $true)][string]$SearchBase,
        [Parameter(Mandatory = $true)][string]$Server
    )
    return @(Get-ADObject -LDAPFilter '(gPLink=*)' -SearchBase $SearchBase -SearchScope Subtree `
        -Server $Server -Properties gPLink, distinguishedName -ErrorAction Stop |
        Where-Object { ([string]$_.gPLink) -match [regex]::Escape($GuidText) })
}

function ConvertFrom-GppCpassword {
    param([Parameter(Mandatory = $true)][string]$Cpassword)
    $key = [byte[]]@(
        0x4e, 0x99, 0x06, 0xe8, 0xfc, 0xb6, 0x6c, 0xc9,
        0xfa, 0xf4, 0x93, 0x10, 0x62, 0x0f, 0xfe, 0xe8,
        0xf4, 0x96, 0xe8, 0x06, 0xcc, 0x05, 0x79, 0x90,
        0x20, 0x9b, 0x09, 0xa4, 0x33, 0xb6, 0x6c, 0x1b
    )
    $iv = New-Object byte[] 16
    $raw = [Convert]::FromBase64String($Cpassword)
    $aes = [System.Security.Cryptography.Aes]::Create()
    try {
        $aes.KeySize = 256
        $aes.BlockSize = 128
        $aes.Key = $key
        $aes.IV = $iv
        $aes.Mode = [System.Security.Cryptography.CipherMode]::CBC
        $aes.Padding = [System.Security.Cryptography.PaddingMode]::None
        $decryptor = $aes.CreateDecryptor()
        try {
            $padded = $decryptor.TransformFinalBlock($raw, 0, $raw.Length)
        } finally {
            $decryptor.Dispose()
        }
    } finally {
        $aes.Dispose()
    }
    $padLength = [int]$padded[$padded.Length - 1]
    if ($padLength -lt 1 -or $padLength -gt 16 -or $padLength -gt $padded.Length) {
        throw 'Invalid GPP cpassword padding.'
    }
    for ($i = $padded.Length - $padLength; $i -lt $padded.Length; $i++) {
        if ([int]$padded[$i] -ne $padLength) {
            throw 'Invalid GPP cpassword padding.'
        }
    }
    $plainBytes = New-Object byte[] ($padded.Length - $padLength)
    [Array]::Copy($padded, 0, $plainBytes, 0, $plainBytes.Length)
    return [System.Text.Encoding]::Unicode.GetString($plainBytes)
}

$gpo = Get-GPO -Name $gpoName -Domain $domain -Server $dcFqdn -ErrorAction SilentlyContinue

if ($Action -eq 'apply') {
    $existingGpo = $null -ne $gpo
    if (-not $existingGpo) {
        $Ansible.Changed = $true
        if ($Ansible.CheckMode) {
            Write-Output "NORTH_PHASE05_06_GPP=WOULD_CREATE gpo=$gpoName"
            return
        }
        $gpo = New-GPO -Name $gpoName -Domain $domain -Server $dcFqdn -Comment $gpoComment
    }

    $guidText = $gpo.Id.ToString('B').ToUpperInvariant()
    $gpoRoot = Join-Path $env:SystemRoot "SYSVOL\sysvol\$domain\Policies\$guidText"
    $groupsDir = Join-Path $gpoRoot 'Machine\Preferences\Groups'
    $xmlPath = Join-Path $groupsDir 'Groups.xml'

    if ($existingGpo) {
        if ([string]$gpo.Description -cne $gpoComment) {
            throw "Existing GPO '$gpoName' ($guidText) does not carry the Kingdoms NORTH fixture ownership comment; refusing to modify or remove it."
        }
        if (Test-Path -LiteralPath $xmlPath -PathType Leaf) {
            $currentOwnedXml = Get-Content -LiteralPath $xmlPath -Raw -ErrorAction Stop
            if ($currentOwnedXml -notmatch [regex]::Escape($expectedCpassword)) {
                throw "Existing GPO '$gpoName' ($guidText) contains a different Groups.xml; refusing to modify it."
            }
        }
    }

    $linkedContainers = @(Get-GppGpoLinks -GuidText $guidText -SearchBase $domainDn -Server $dcFqdn)
    if ($linkedContainers.Count -gt 0) {
        throw "NORTH Phase 05/06 GPP fixture GPO '$gpoName' must remain unlinked; found $($linkedContainers.Count) link container(s)."
    }

    $xmlChanged = $true
    if (Test-Path -LiteralPath $xmlPath -PathType Leaf) {
        $currentXml = Get-Content -LiteralPath $xmlPath -Raw -ErrorAction Stop
        $xmlChanged = (Normalize-Text $currentXml) -cne (Normalize-Text $desiredXml)
    }

    if ($xmlChanged) {
        $Ansible.Changed = $true
        if (-not $Ansible.CheckMode) {
            New-Item -ItemType Directory -Path $groupsDir -Force | Out-Null
            $utf8NoBom = New-Object System.Text.UTF8Encoding($false)
            [System.IO.File]::WriteAllText($xmlPath, ((Normalize-Text $desiredXml) + "`r`n"), $utf8NoBom)
        }
    }

    if ($Ansible.CheckMode) {
        Write-Output "NORTH_PHASE05_06_GPP=WOULD_APPLY gpo=$gpoName id=$guidText changed=$($Ansible.Changed.ToString().ToLowerInvariant())"
        return
    }
    if (-not (Test-Path -LiteralPath $xmlPath -PathType Leaf)) {
        throw 'NORTH Phase 05/06 GPP fixture Groups.xml was not written.'
    }
    Write-Output "NORTH_PHASE05_06_GPP=APPLIED gpo=$gpoName id=$guidText changed=$($Ansible.Changed.ToString().ToLowerInvariant())"
    return
}

if ($Action -eq 'remove') {
    if ($null -eq $gpo) {
        Write-Output 'NORTH_PHASE05_06_GPP=ABSENT'
        Write-Output 'NORTH_PHASE05_06_GPP_REMOVE=PASS'
        return
    }

    $guidText = $gpo.Id.ToString('B').ToUpperInvariant()
    $gpoRoot = Join-Path $env:SystemRoot "SYSVOL\sysvol\$domain\Policies\$guidText"
    $xmlPath = Join-Path $gpoRoot 'Machine\Preferences\Groups\Groups.xml'

    if ([string]$gpo.Description -cne $gpoComment) {
        throw "Existing GPO '$gpoName' ($guidText) does not carry the Kingdoms NORTH fixture ownership comment; refusing to remove it."
    }
    if (Test-Path -LiteralPath $xmlPath -PathType Leaf) {
        $currentOwnedXml = Get-Content -LiteralPath $xmlPath -Raw -ErrorAction Stop
        if ($currentOwnedXml -notmatch [regex]::Escape($expectedCpassword)) {
            throw "Existing GPO '$gpoName' ($guidText) contains a different Groups.xml; refusing to remove it."
        }
    }
    $linkedContainers = @(Get-GppGpoLinks -GuidText $guidText -SearchBase $domainDn -Server $dcFqdn)
    if ($linkedContainers.Count -gt 0) {
        throw "Refusing to remove linked GPO '$gpoName'; remove its link explicitly first."
    }

    $Ansible.Changed = $true
    if ($Ansible.CheckMode) {
        Write-Output "NORTH_PHASE05_06_GPP=WOULD_REMOVE gpo=$gpoName id=$guidText"
        return
    }
    Remove-GPO -Name $gpoName -Domain $domain -Server $dcFqdn -Confirm:$false -ErrorAction Stop
    if ($null -ne (Get-GPO -Name $gpoName -Domain $domain -Server $dcFqdn -ErrorAction SilentlyContinue)) {
        throw "GPO '$gpoName' still exists after removal."
    }
    for ($attempt = 0; $attempt -lt 20 -and (Test-Path -LiteralPath $xmlPath); $attempt++) {
        Start-Sleep -Milliseconds 500
    }
    if (Test-Path -LiteralPath $xmlPath) {
        throw "Groups.xml for '$gpoName' still exists after GPO removal."
    }
    Write-Output "NORTH_PHASE05_06_GPP=REMOVED gpo=$gpoName id=$guidText"
    Write-Output 'NORTH_PHASE05_06_GPP_REMOVE=PASS'
    return
}

if ($null -eq $gpo) {
    throw "NORTH Phase 05/06 GPP fixture GPO '$gpoName' is absent."
}
if ([string]$gpo.Description -cne $gpoComment) {
    throw "Existing GPO '$gpoName' does not carry the Kingdoms NORTH fixture ownership comment."
}

$guidText = $gpo.Id.ToString('B').ToUpperInvariant()
$gpoRoot = Join-Path $env:SystemRoot "SYSVOL\sysvol\$domain\Policies\$guidText"
$xmlPath = Join-Path $gpoRoot 'Machine\Preferences\Groups\Groups.xml'

if (-not (Test-Path -LiteralPath $xmlPath -PathType Leaf)) {
    throw "NORTH Phase 05/06 GPP fixture Groups.xml is absent at $xmlPath."
}
$currentXml = Get-Content -LiteralPath $xmlPath -Raw -ErrorAction Stop
if ((Normalize-Text $currentXml) -cne (Normalize-Text $desiredXml)) {
    throw 'NORTH Phase 05/06 GPP Groups.xml differs from the expected fixture content.'
}
$linkedContainers = @(Get-GppGpoLinks -GuidText $guidText -SearchBase $domainDn -Server $dcFqdn)
if ($linkedContainers.Count -gt 0) {
    throw "NORTH Phase 05/06 GPP fixture GPO '$gpoName' is unexpectedly linked."
}
[xml]$xmlDoc = $currentXml
$properties = $xmlDoc.SelectSingleNode('/Groups/User/Properties')
if ($null -eq $properties -or
    $properties.GetAttribute('cpassword') -cne $expectedCpassword -or
    $properties.GetAttribute('userName') -cne $accountName) {
    throw 'NORTH Phase 05/06 GPP Groups.xml properties do not match the expected fixture.'
}
$decrypted = ConvertFrom-GppCpassword -Cpassword $expectedCpassword
if ($decrypted -cne $expectedPlaintext) {
    throw 'NORTH Phase 05/06 GPP cpassword known-answer verification failed.'
}

Write-Output "NORTH_PHASE05_06_GPP_GPO=$gpoName"
Write-Output "NORTH_PHASE05_06_GPP_ID=$guidText"
Write-Output 'NORTH_PHASE05_06_GPP_LINKED=False'
Write-Output "NORTH_PHASE05_06_GPP_ACCOUNT=$accountName"
Write-Output 'NORTH_PHASE05_06_GPP_KNOWN_ANSWER=True'
Write-Output 'NORTH_PHASE05_06_GPP=PASS'
