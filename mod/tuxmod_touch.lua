-- TUXMod: tap the run button once to start running, tap again to walk.
local sprinting = false

local function Release()
	if ( sprinting ) then
		sprinting = false
		RunConsoleCommand( "-speed" )
	end
end

concommand.Add( "tuxmod_sprint_toggle", function()
	sprinting = !sprinting
	RunConsoleCommand( sprinting and "+speed" or "-speed" )
end, nil, "TUXMod: toggle running (tap to run, tap again to walk)." )

hook.Add( "InitPostEntity", "tuxmod_sprint_toggle", Release )

hook.Add( "Think", "tuxmod_sprint_toggle", function()
	if ( !sprinting ) then return end
	local ply = LocalPlayer()
	if ( !IsValid( ply ) or !ply:Alive() ) then Release() end
end )
