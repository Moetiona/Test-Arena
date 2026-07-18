RESET = "\033[0m"


COLORS = {
    "ally": "\033[92m",
    "enemy": "\033[91m",
    "thin_wood": "\033[93m",
    "thick_wood": "\033[33m",
    "thin_steel": "\033[37m",
    "thick_steel": "\033[90m",
    "concrete": "\033[97m",
    "danger": "\033[91m",
    "warning": "\033[93m",
    "safe": "\033[92m",
    "weapon": "\033[96m",
    "ammo": "\033[93m",
}


def colorize(text: str, color_name: str) -> str:
    color = COLORS.get(color_name, "")
    if not color:
        return text
    return f"{color}{text}{RESET}"


def cover_color(material: str, thickness: str) -> str:
    if material == "木板" and thickness == "薄":
        return "thin_wood"
    if material == "木板" and thickness == "厚":
        return "thick_wood"
    if material == "钢板" and thickness == "薄":
        return "thin_steel"
    if material == "钢板" and thickness == "厚":
        return "thick_steel"
    if material == "混凝土":
        return "concrete"
    return ""
