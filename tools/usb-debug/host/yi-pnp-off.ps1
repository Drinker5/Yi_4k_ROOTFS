if ($args.Count -ne 0) {
    throw 'Arguments are not allowed.'
}

Get-PnpDevice -PresentOnly -ErrorAction Stop | Where-Object InstanceId -Match "^USB\\" | Select-Object -ExpandProperty InstanceId
