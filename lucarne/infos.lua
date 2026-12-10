-- Informations de Lucarne par-dessus l'image : images par seconde, images perdues, rafraîchissement de l'écran,
-- retard mesuré. La touche I les affiche ou les cache ; Lucarne en est prévenu (script-message lucarne infos-oui
-- ou infos-non) pour garder le choix. Lucarne peut aussi les montrer ou les cacher : script-message-to
-- lucarne_infos afficher oui|non.
local options = require "mp.options"

local o = {
    visible = false,
    retard = "",        -- retard mesuré par Lucarne, en ms (vide : pas encore mesuré pour ce mode)
    mode = "",          -- libellé du mode de la carte
}
options.read_options(o, "lucarne_infos")

local calque = mp.create_osd_overlay("ass-events")
calque.z = 10
local minuterie = nil

local function nombre(propriete)
    return mp.get_property_number(propriete)
end

local function ligne(nom, valeur)
    return "{\\b1}" .. nom .. "{\\b0}  " .. valeur
end

local function texte()
    local lignes = {}
    local w, h = nombre("video-params/w"), nombre("video-params/h")
    local entete = "Lucarne"
    if o.mode ~= "" then entete = entete .. " · " .. o.mode
    elseif w and h then entete = entete .. string.format(" · %d×%d", w, h) end
    table.insert(lignes, "{\\b1}" .. entete .. "{\\b0}")
    local cadence = nombre("estimated-vf-fps")     -- d'après l'heure des images livrées par la carte
    if cadence and cadence > 0 then
        table.insert(lignes, ligne("Images", string.format("%.1f i/s", cadence)))
    else
        table.insert(lignes, ligne("Images", "…"))
    end
    local ecran = nombre("display-fps")
    if ecran and ecran > 0 then table.insert(lignes, ligne("Écran", string.format("%.0f Hz", ecran))) end
    local perdues = (nombre("frame-drop-count") or 0) + (nombre("decoder-frame-drop-count") or 0)
    table.insert(lignes, ligne("Perdues", tostring(math.floor(perdues))))
    local retard = tonumber(o.retard)
    if retard then
        table.insert(lignes, ligne("Retard", string.format("%.0f ms (mesuré)", retard)))
    else
        table.insert(lignes, ligne("Retard", "non mesuré"))
    end
    -- Graphite : texte clair, contour sombre, fond translucide ; en haut à gauche, petite taille
    local style = "{\\an7\\fs22\\bord2\\shad0\\1c&HE6E6E6&\\3c&H1E1E1E&\\4a&H60&}"
    return style .. table.concat(lignes, "\\N")
end

local function rafraichir()
    calque.data = texte()
    calque:update()
end

local function montrer(oui, prevenir)
    if oui == (minuterie ~= nil) then return end
    o.visible = oui
    if oui then
        rafraichir()
        minuterie = mp.add_periodic_timer(0.5, rafraichir)
    else
        if minuterie then minuterie:kill() end
        minuterie = nil
        calque:remove()
    end
    if prevenir then
        mp.commandv("script-message", "lucarne", oui and "infos-oui" or "infos-non")
    end
end

mp.add_forced_key_binding("i", "basculer", function() montrer(not o.visible, true) end)
mp.add_forced_key_binding("I", "basculer-maj", function() montrer(not o.visible, true) end)
mp.register_script_message("afficher", function(valeur) montrer(valeur == "oui", false) end)

if o.visible then montrer(true, false) end
