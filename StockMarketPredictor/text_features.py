import html,re

def normalize_financial_text(text):
    """Normalize markup/links, preserve ticker and financial language."""
    text=html.unescape(str(text)).lower()
    text=re.sub(r"https?://\S+|www\.\S+"," ",text)
    text=re.sub(r"@[a-z0-9_]+"," @user ",text)
    return " ".join(text.split())
