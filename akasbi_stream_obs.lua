-- Akasbi Stream — OBS script: starts the companion app when OBS starts.
-- (c) Mouhssine Akasbi · MIT
obs = obslua

function script_description()
  return "<b>Akasbi Stream</b><br>يشغّل Akasbi Stream تلقائياً مع OBS · Starts Akasbi Stream with OBS<br><small>Mouhssine Akasbi</small>"
end

function script_load(settings)
  local dir = script_path()
  if package.config:sub(1, 1) == "\\" then
    local bat = (dir .. "start_windows.bat"):gsub("/", "\\")
    os.execute('start "Akasbi Stream" /min "' .. bat .. '" --no-browser')
  else
    os.execute('cd "' .. dir .. '" && chmod +x start_mac.command && (nohup ./start_mac.command --no-browser >/tmp/akasbi-stream.log 2>&1 &)')
  end
end
