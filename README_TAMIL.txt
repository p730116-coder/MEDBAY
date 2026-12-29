MEDBAY - PYTHON EDITION (Windows)

தேவையானவை:
1. Windows 10/11
2. Python 3.10 அல்லது அதற்கு மேல் (python.org-ல் இருந்து install செய்யவும்)
   Install செய்யும்போது "Add Python to PATH" என்பதை tick செய்யவும்.

Install / Run:
1. இந்த ZIP-ஐ Extract செய்யவும்.
2. Extract ஆன MEDBAY_PYTHON folder திறக்கவும்.
3. run_windows.bat மீது double-click செய்யவும்.
4. முதல் முறை Flask தானாக install ஆகும்.
5. கருப்பு Command Prompt window-ஐ மூட வேண்டாம்.
6. Browser-ல் http://127.0.0.1:5000 திறக்கவும்.
7. Register செய்து பயன்படுத்தத் தொடங்கவும்.

Features:
- Register / Login (password hashing)
- Dashboard totals
- Add / Edit / Delete medicine
- Search and status filter
- Safe / Expiring Soon / Expired calculation
- Reports and print
- SQLite database (medbay.db தானாக உருவாகும்)

Status:
- Expired: expiry date இன்று முன்
- Expiring Soon: இன்று முதல் அடுத்த 30 நாட்களுக்குள்
- Safe: 30 நாட்களுக்கு மேல் உள்ளது
குறிப்பு: Safe என்பது expiry-date அடிப்படையிலான inventory status மட்டுமே; மருந்து பாதுகாப்பு உத்தரவாதம் அல்ல. காலாவதியான மருந்துகளை பயன்படுத்த வேண்டாம்.

முக்கியம்:
- இந்த version-க்கு XAMPP தேவையில்லை.
- இது local computer-ல் இயங்கும் starter application.
- Android PWA/online hosting மற்றும் push notifications இந்த starter-ல் முழுமையாக அமைக்கப்படவில்லை.
- Production-க்கு deploy செய்வதற்கு முன் SECRET_KEY மாற்றி, HTTPS மற்றும் security hardening செய்ய வேண்டும்.
