# Trend Khabar 24 — शुरुआती संस्करण
1. GitHub में नया repository बनाएं। ZIP खोलकर सभी फाइलें, छिपी `.github` directory सहित, अपलोड करें (Termux git उपयोग करना आसान हो सकता है)।
2. Google AI Studio से Gemini API key लें। GitHub Settings > Secrets and variables > Actions > New repository secret में GEMINI_API_KEY नाम से रखें। Billing सक्षम न करें; grounding की मुफ्त उपलब्धता पहले जांचें।
3. Cloudflare Pages में Git repository जोड़ें। Build command `python3 build.py`, output directory `public` रखें। Python उपलब्ध न हो तो build environment में सक्षम करें।
4. Cloudflare URL मिलने पर config.json में site_url और contact भरें। Commit करें।
5. GitHub Actions में Trending articles > Run workflow चलाएं। Logs देखें। Cloudflare में नया deployment जांचें।
6. config.json में auto_publish false करने से नए लेख draft रहेंगे। content JSON में published बदलकर समीक्षा करें। यह GitHub आधारित नियंत्रण है, अलग admin dashboard नहीं।
सीमाएं: वास्तविक RSS, Gemini और Cloudflare यहां लाइव टेस्ट नहीं हुए। Gemini grounding उपलब्ध न हो तो generation रुक सकती है। AI verification स्वतंत्र तथ्य-जांच नहीं है; प्रकाशन से पहले समीक्षा बेहतर है। हर रन में उस समय के top 10 देखे जाते हैं, पूरे दिन की अंतिम ranking नहीं। अधिकतम 10 generation प्रतिदिन (draft सहित)। पुराने लेख स्वतः अपडेट नहीं होते। फोटो, विज्ञापन, analytics और अलग admin UI इस संस्करण में नहीं हैं। AdSense के पहले संपर्क और गोपनीयता पेज वास्तविक विवरण से अपडेट करें। GitHub schedule में देरी हो सकती है।
