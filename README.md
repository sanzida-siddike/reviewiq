ReviewIQ 📊
Customer review & complaint intelligence for Bangla, English and Banglish.

Big tools are expensive and English-only. ReviewIQ is an affordable AI agent that understands Banglish reviews and tells small businesses exactly what to fix.

Screenshots
Home	Results
Home	Results
Upset customers	Ask AI
Customers	Ask AI
Report	Bangla mode
Report	Bangla
What it does
Upload a CSV / Excel of reviews or comments, paste them, or try the sample data.
AI reads every review: language (Bangla / English / Banglish), sentiment, problems (delivery, quality, price, service, packaging, size, refund) and churn risk.
Dashboard: problem share, sentiment by week, rising-problem trend, language mix, what customers love.
🚨 Alerts: customers likely to leave (refund requests, "ar kinbo na", fraud claims).
✅ Action plan: 3–5 prioritised, practical fixes backed by numbers.
💬 Reply drafts: written in the customer's own language and script (Banglish gets Banglish).
📄 Report in Bangla or English, download as PDF / Excel / Text.
🎯 Accuracy check: add a true_label column and ReviewIQ measures its own accuracy, per language.
Full UI in বাংলা | English, light / dark mode, works on phone.

Tech
Python · Streamlit · Groq LLM (openai/gpt-oss-120b, batched JSON classification) · pandas · Plotly · openpyxl · fpdf2. Without an API key it runs in demo mode with a keyword-based Bangla/Banglish/English classifier.

Run locally
py -m pip install -r requirements.txt
py -m streamlit run app.py
Put your key in .streamlit/secrets.toml (never uploaded to GitHub):

GROQ_API_KEY = "your-key-here"
Author
Made by Sanzida Siddike

