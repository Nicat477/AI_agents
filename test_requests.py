import requests

r = requests.get("https://api39.unipile.com:16990/api/v1/webhooks", timeout=15)
print(r.status_code, r.text)