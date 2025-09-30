# 1. Introduction

CockpitGPT empowers users to interact with the company’s financial data and Cockpit dashboards using simple, natural language queries. Whether you’re looking for a quick definition or the latest financial performance, the chat application connects you with the right data from our backend databases (separated into Functional Areas) and Cockpit Tableau dashboards.

**Key Features:**
- Retrieve definitions of core financial metrics or dimensional data
- Identify Cockpit dashboards that visualize the data you’re seeking
- Perform calculations such as growth rates and comparisons
- Simple, conversational interface—no SQL or dashboard navigation required

**Intended Users:**  
Cockpit users: financial analysts, business managers, executives, and anyone needing quick access to company financial information.

**Data Sources:**
- **Databases:** Mainly SPOT data: Summarized financial data, split into functional areas.
- **Dashboards:** Cockpit Tableau-based visualizations and reports.

---

# 2. What Can I Ask About?

CockpitGPT supports three main types of questions:

1. **Definitions:**  
   Ask for explanations / definitions of financial terms or metrics.  
   *Example:*  
   “What is Net Revenue?”

2. **Data/Dashboard Retrieval:**  
   Ask for numbers, breakdowns, or dashboard recommendations.  
   *Example:*  
   “What is Net Revenue in EMEA in 2024 by BU?”

3. **Calculations:**  
   Request calculations that require combining or comparing multiple data points.  
   *Example:*  
   “What is the growth in Net Revenue in EMEA in 2024?”

You can ask about:
- Any financial metric available in our system
- Data broken down by Region, BU, OU, time period, etc.
- Information available in our Cockpit Tableau dashboards
- Metrics from the Actuals, Plan, Forecasts, these are in the format PxF where 'x' is the period of the Forecast you want to use (e.g. What is the All OpEx in Europe in P8 from P5F?)

---

# 3. How to Ask Questions

**Natural Language:**  
You don’t need to use templates. Just type your question as you’d ask a colleague.

**Some examples:**

**Definition:**  
- “What is Gross Margin?”
- “Define OPEX.”

**Data Retrieval:**  
- “Show me Net Revenue by OU for Q1 2024.”
- “What was the Gross Profit in North America in 2024?”

**Dashboard Lookup:**  
- “Which dashboards show Operating Expenses by region?”

**Calculation:**  
- “What is the All OpEx in P5 of 2024 and is it better or worse than Plan?”
- “What is the Growth in COGS for P5 of 2025?”

**Best Practices:**
- Specify the metric(s) you care about, do not use more than 3 metrics
- If specifying multiple metrics, they should be basic data retrieval, not calculations
- Include filters (year, Region, BU) if needed
- For calculations, be clear about what you want compared or computed

---

# 4. Available Metrics and Schemas

**How to see available metrics:**  
Ask: “What metrics can I ask about?”  
Or: “What metrics are available in [Schema Name]?”  
*e.g.,* “What metrics are available in P&L?”

**Common Schemas (Databases):**
- P&L (Cockpit 1.0 P&L and NOPBT)
- FLNA Topline (FLNA Topline 2.0)

**Dashboards:**  
Cockpit Tableau dashboards visualize metrics across various breakdowns.  
Ask: “Which dashboards cover Net Revenue?”

**Tip:**  
The application can provide lists of all metrics or those available in a specific schema or dashboard.

---

# 5. How the System Works

**Three Types of Queries:**

**Definition:**  
The system searches a glossary and returns the official definition of your term.

**Data/Dashboard Retrieval:**  
Your question is converted into a SQL query to retrieve the data from the relevant schema(s).  
The system also checks Cockpit dashboard metadata and suggests relevant Cockpit Tableau dashboards.  
The raw results are summarized for you.

**Calculation:**  
The system breaks down your request into two or more queries (for each required data point).  
Each query is run, then the system (using an LLM) combines the results according to your calculation (e.g. growth, difference).  
Final answer is presented in plain language, with supporting numbers.

**Behind the Scenes:**  
The chat application uses an advanced language model (LLM) to understand your question and summarize results.  
The system automatically matches your request to the best data source and visual assets.

---

# 6. Best Practices & Tips

- **Be Specific:** Include dimensions (year, business unit, region) if you want filtered results.
- **Use Known Metrics:** Try to use metric names as they appear in dashboards or reports.
- **Start Simple:** If your first attempt doesn’t yield the answer you expect, try a simpler question or ask for help.
- **Explore:** If unsure what to ask, start with “What can I ask about?” or “What dashboards are available?”

**If you get a confusing answer:**
- Try rephrasing your question
- Check for typos in metric or schema names
- For complex terms, enclose in quotes (e.g. What is the "NCI ex Fx" in EMEA in 2024?)
- Ask for help or clarification

---

# 7. Glossary and Definitions

To get the definition of any financial term, simply ask:  
“What is [term]?”  
“Define [term]”  
*e.g.,* "What it Net Revenue?"

The system will return the official company definition from our financial glossary.

---

# 8. Frequently Asked Questions (FAQs)

**Q: What if my question isn’t understood?**  
A: Try rephrasing, using a different metric name, enclosing complex terms in quotes, or specifying more details.

**Q: How up-to-date is the data?**  
A: Most data sources are updated daily.

**Q: Can I export or download data?**  
A: Currently, data can be viewed in chat, it cannot be exported

**Q: Who do I contact for more help?**  
A: Contact [CockpitGPT@pepsico.com].

---

# 9. Troubleshooting & Support

If you get an error message:  
Try rewording your question. If the error persists, contact support.

To report an issue:  
Email [CockpitGPT@pepsico.com] or use the in-app feedback feature.

---

# 10. Appendices

**A. List of All Metrics**  
***P&L Schema: Metrics***
- A&M
- All OpEx
- All other Income
- COGS
- CTS (S&D + D&A)
- Commodities
- Distribution
- FG/Copack
- G&A
- Gross Profit
- Gross Sales
- JV Income
- MC
- MOH/Other
- NOPBT
- Net Revenue
- OI/(OE)
- Other Expense
- S&D
- Selling
- Trade Spend
- Volumes
- Volumes CUS

**P&L Schema: NOPBT CoC Metrics**
- COGS Inflation
- COGS Inflation ex Fx
- COGS Productivity
- CoC Volume
- CoMan Fx
- CoMan Inflation
- CoMan Investments
- CoMan Productivity
- CoMan/GP Fx
- CoMan/GP Inflation ex Fx
- GP Fx
- GP Inflation
- GP Investments
- GP Productivity
- Investments
- Make Inflation
- Make Productivity
- Market Investments
- Mix
- NCI
- NCI Investments
- NCI ex Fx
- Net COGS Inflation
- Net OpEx Inflation
- Net Rate Inflation
- OpEx Inflation
- OpEx Productivity
- Other/M&A
- Pricing
- Rate Inflation

***FLNA Topline: Metrics***
- Consumption Units
- Coupons
- Distributor Discounts
- Gross Sales
- Net Cases
- Net Revenue
- On-Shelf Units
- Stales
- Ticket Sales
- Trade Spend
- Volumes

**B. Example Queries**  
- “Show me Net Revenue for APAC in 2024.”
- “What is the Growth in Gross Margin for EMEA in 2024?”
- “Which dashboards cover Gross Sales by Product Line?”

---
