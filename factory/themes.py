"""Town themes and time-of-day lighting for the "In this town" format."""

TIMES = {
    # sky top, sky bottom, light tint, ambient, diffuse, fog colour, moon/sun
    "day": dict(sky=("#6fb8ff", "#e6f4ff"), tint=(1.0, 0.98, 0.94), ambient=0.66, diffuse=0.46, fog="#dcecf8", orb="sun"),
    "sunset": dict(sky=("#c2405c", "#ff9a5c"), tint=(1.08, 0.78, 0.62), ambient=0.58, diffuse=0.55, fog="#f08a5e", orb="sun_low"),
    "dusk": dict(sky=("#6c5ccf", "#f3b0a0"), tint=(0.9, 0.82, 1.0), ambient=0.6, diffuse=0.45, fog="#c8a0c8", orb=None),
    "night": dict(sky=("#1c2384", "#5a5fc8"), tint=(0.8, 0.78, 1.04), ambient=0.52, diffuse=0.42, fog="#4a50b0", orb="moon", fog_k=0.45),
    "golden": dict(sky=("#5a3a10", "#c58a2c"), tint=(1.15, 0.95, 0.62), ambient=0.7, diffuse=0.38, fog="#b98030", orb=None),
    "red": dict(sky=("#5c0f12", "#b3261e"), tint=(1.2, 0.55, 0.5), ambient=0.6, diffuse=0.5, fog="#8a1c18", orb=None),
}

THEMES = {
    "desert_kingdom": dict(
        ground="#e2bd86", road="#d4aa72", walls=["#e9d2a6", "#dcb984", "#cfa673", "#e5c79a"], trim="#2aa198",
        roof="flat", roof_col="#c9a06b", door="#7a4b2a", window="#3b2a1e", tree="palm", landmark="pyramids",
        prop="pots", banner=["#e63946", "#2a9d8f", "#3a86ff", "#ffbe0b"], torch=True,
        clothes=["#f1e6cf", "#e8dcc0", "#d9c7a3", "#f5efe0"], belt="#2aa198", pants=["#e8dcc0", "#d9c7a3"],
        interior_wall="#e7c992", floor_in="#c9905a", hall="#d9a441", creature="stone_golem",
        names=["Amun", "Nefi", "Tari", "Sefu", "Kemi", "Ramy", "Nuru", "Isa"]),
    "medieval_village": dict(
        ground="#7fae5b", road="#a49c8e", walls=["#efe6d2", "#e7dcc3", "#f3ecdc"], trim="#5b3a24",
        roof="pitched", roof_col="#a0432f", door="#5b3a24", window="#2b2b3a", tree="oak", landmark="castle",
        prop="barrels", banner=["#c1121f", "#ffd166", "#1d3557"], torch=True,
        clothes=["#6b8e4e", "#8d6e63", "#a33b2f", "#3d5a80", "#c9b28a"], belt="#4e342e", pants=["#5d4037", "#3e4a3d"],
        interior_wall="#d8c9a8", floor_in="#8d6748", hall="#9a9a9a", creature="black_knight",
        names=["Elric", "Mara", "Tom", "Wren", "Edda", "Rolf", "Ivy", "Bram"]),
    "snow_village": dict(
        ground="#eef4fb", road="#d5e1ee", walls=["#8b5a3c", "#9c6b47", "#7a4c31"], trim="#f8fbff",
        roof="pitched", roof_col="#f4f8ff", door="#4a2f1e", window="#ffd27a", tree="pine", landmark="mountain",
        prop="lanterns", banner=["#e63946", "#ffffff", "#2a9d8f"], torch=True,
        clothes=["#c1121f", "#1d3557", "#2a9d8f", "#6d597a", "#e9c46a"], belt="#ffffff", pants=["#3d405b", "#264653"],
        interior_wall="#a47148", floor_in="#7f5539", hall="#bcd4e6", creature="yeti",
        names=["Sven", "Aila", "Nils", "Freya", "Oskar", "Liv", "Eero", "Saga"]),
    "japanese_village": dict(
        ground="#c9b99a", road="#b8a888", walls=["#f3ead7", "#efe3c8"], trim="#3b2a20",
        roof="pagoda", roof_col="#38404f", door="#3b2a20", window="#e8d8b0", tree="cherry", landmark="pagoda",
        prop="lanterns", banner=["#c1121f", "#ffffff"], torch=False,
        clothes=["#c1121f", "#1d3557", "#f1faee", "#6a4c93", "#2b2d42"], belt="#c1121f", pants=["#2b2d42", "#3d405b"],
        interior_wall="#efe3c8", floor_in="#c8b07a", hall="#8b1e1e", creature="oni_samurai",
        names=["Haru", "Yuki", "Ren", "Aiko", "Sora", "Kenji", "Mei", "Taro"]),
    "pirate_harbor": dict(
        ground="#e8d5a8", road="#a0785a", walls=["#f4a261", "#e9c46a", "#8ecae6", "#ffb4a2", "#90be6d"], trim="#ffffff",
        roof="pitched", roof_col="#7f5539", door="#5c3d2e", window="#2b2d42", tree="palm", landmark="lighthouse",
        prop="barrels", banner=["#111111", "#ffffff", "#c1121f"], torch=True,
        clothes=["#ffffff", "#c1121f", "#1d3557", "#f1e6cf", "#222222"], belt="#5c3d2e", pants=["#3d405b", "#5c3d2e"],
        interior_wall="#a47148", floor_in="#7f5539", hall="#5c3d2e", creature="ghost_pirate",
        names=["Finn", "Rosa", "Jack", "Nell", "Silas", "Mae", "Cole", "Pip"]),
    "jungle_village": dict(
        ground="#5e9e4a", road="#a1824a", walls=["#c2a06a", "#b08d57", "#d1b27c"], trim="#6b4f2a",
        roof="straw", roof_col="#d9b45a", door="#4e3620", window="#2b2015", tree="jungle", landmark="ziggurat",
        prop="pots", banner=["#ff595e", "#ffca3a", "#8ac926"], torch=True,
        clothes=["#e76f51", "#2a9d8f", "#e9c46a", "#f4a261", "#606c38"], belt="#e9c46a", pants=["#6b4f2a", "#8d6e63"],
        interior_wall="#b08d57", floor_in="#8d6e63", hall="#7a8a5a", creature="stone_idol",
        names=["Tamo", "Ixi", "Koa", "Lani", "Rua", "Mika", "Tiki", "Ana"]),
    "wild_west": dict(
        ground="#d9a066", road="#c58b52", walls=["#a0522d", "#b5703f", "#8b5a2b", "#c68a54"], trim="#f1e6cf",
        roof="flat", roof_col="#6d4c41", door="#4e342e", window="#2b2015", tree="cactus", landmark="mesa",
        prop="barrels", banner=["#c1121f", "#ffffff", "#1d3557"], torch=False,
        clothes=["#c1121f", "#f1e6cf", "#6d4c41", "#3d5a80", "#e9c46a"], belt="#4e342e", pants=["#3d405b", "#6d4c41"],
        interior_wall="#a47148", floor_in="#7f5539", hall="#6d4c41", creature="shadow",
        names=["Wyatt", "June", "Clay", "Dot", "Hank", "Lou", "Bo", "Ruby"]),
    "neon_city": dict(
        ground="#22223b", road="#1b1b2f", walls=["#2b2d42", "#3d405b", "#1d3557"], trim="#ff2e88",
        roof="flat", roof_col="#14142b", door="#111111", window="#4cc9f0", tree="none", landmark="tower",
        prop="lanterns", banner=["#ff2e88", "#4cc9f0", "#f9f871"], torch=False,
        clothes=["#ff2e88", "#4cc9f0", "#7209b7", "#f1f1f1", "#222222"], belt="#4cc9f0", pants=["#222222", "#3d405b"],
        interior_wall="#2b2d42", floor_in="#1b1b2f", hall="#3a0ca3", creature="robot",
        names=["Nova", "Jax", "Zia", "Rex", "Lumi", "Kip", "Vee", "Ash"]),
}

CREATURES = {
    # body, accent, eye glow, extra parts, scale
    "stone_golem": dict(body="#9c8f7a", accent="#2ec4b6", eyes="#7ff6ff", parts=["shoulders", "cracks"], scale=2.3),
    "black_knight": dict(body="#2b2d42", accent="#c1121f", eyes="#ff3b3b", parts=["helmet", "plume", "shoulders"], scale=2.0),
    "yeti": dict(body="#f1f5fa", accent="#9fb8cc", eyes="#5ad1ff", parts=["fur", "horns"], scale=2.5),
    "oni_samurai": dict(body="#8b1e1e", accent="#ffd166", eyes="#fff275", parts=["horns", "shoulders", "helmet"], scale=2.1),
    "ghost_pirate": dict(body="#7fffd4", accent="#0b3d2e", eyes="#eaffff", parts=["hat", "glow"], scale=1.9),
    "stone_idol": dict(body="#6b7f5a", accent="#ffd166", eyes="#ffef5a", parts=["mask", "shoulders"], scale=2.6),
    "shadow": dict(body="#101018", accent="#3a3a55", eyes="#ffffff", parts=["glow", "hat"], scale=2.0),
    "robot": dict(body="#8d99ae", accent="#ff2e88", eyes="#4cc9f0", parts=["antenna", "shoulders"], scale=2.2),
}

# The channel's recurring hero (original design). Outfit colours come from the theme.
HERO = dict(skin="#f1c7a0", hair="messy", hair_color="#e07a2f", accessory="scarf", scarf_color="#d62828",
            shirt_detail="none", freckles=True, shoes="#5a3d2b")
