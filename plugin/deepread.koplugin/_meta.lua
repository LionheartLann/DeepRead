local zh = require("gettext").current_lang:match("^zh")
return {
    name = "deepread",
    version = "1.0.0",
    fullname = zh and "划线深读" or "DeepRead",
    description = zh and "解释选段、点按追问，并在个人服务中同步读书对话。"
        or "Explore a highlight, tap to ask follow-ups and sync conversations with your own server.",
}
