# Task 1 RAG Test Report

Run date: 2026-11-21 19:11

Live result: 20/20 questions passed.

API errors: 0. This is a live Groq evaluation, not a mocked result.

Chunk comparison: 250/30, 350/50, and 500/75. Selected: 350/50.

| # | Type | Question | Expected | Answer | Citation | Result | Error |
|---|---|---|---|---|---|---|---|
| 1 | Answerable | What services does NexaCore offer? | workflow automation | Answer: NexaCore offers workflow automation consulting, data dashboard development, and AI readiness training. [1] Source: company_profile.pdf - Page 1 - Chunk 1 | company_profile.pdf - Page 1 - Chunk 1 | Correct |  |
| 2 | Answerable | When is customer support available? | monday to friday | Answer: Customer support is available Monday to Friday from 8:00 AM to 6:00 PM. [1] Source: customer_support_faq.txt - NexaCore Customer Support FAQ - Chunk 4 | customer_support_faq.txt - NexaCore Customer Support FAQ - Chunk 4 | Correct |  |
| 3 | Answerable | How do I contact customer support? | support@nexacore.example | Answer: Send your questions to **support@nexacore.example**. If it’s an urgent service interruption, include “URGENT” in the email subject line. [2] Source: customer_support_faq.txt - NexaCore Customer Support FAQ - Chunk 4 | customer_support_faq.txt - NexaCore Customer Support FAQ - Chunk 4 | Correct |  |
| 4 | Answerable | What is the standard support response time? | one business day | Answer: The support team aims to acknowledge standard enquiries within one business day. [1] Source: customer_support_faq.txt - Response time - Chunk 5 | customer_support_faq.txt - Response time - Chunk 5 | Correct |  |
| 5 | Answerable | What should I do if I cannot sign in? | password reset | Answer: Use the password reset link on the customer portal. If the issue continues, contact Customer Support. [1] Source: customer_support_faq.txt - Response time - Chunk 5 | customer_support_faq.txt - Response time - Chunk 5 | Correct |  |
| 6 | Answerable | What are the standard employee working hours? | 9:30 am | Answer: The standard employee working hours are 9:30 AM to 5:30 PM, Monday through Friday. [1] Source: employee_handbook.docx - NexaCore Employee Handbook - Chunk 10 | employee_handbook.docx - NexaCore Employee Handbook - Chunk 10 | Correct |  |
| 7 | Answerable | How many remote days may eligible employees work? | two days | Answer: Eligible employees may work remotely up to **two days per week** after manager approval. [1] Source: employee_handbook.docx - Support Contacts - Chunk 11 | employee_handbook.docx - Support Contacts - Chunk 11 | Correct |  |
| 8 | Answerable | Which email address is used for Human Resources? | people@nexacore.example | Answer: The Human Resources email address is people@nexacore.example. [1] Source: employee_handbook.docx - Support Contacts - Chunk 11 | employee_handbook.docx - Support Contacts - Chunk 11 | Correct |  |
| 9 | Answerable | What should employees do about suspected security incidents? | without delay | Answer: Employees must report suspected security incidents without delay. [1] Source: data_security_policy.txt - Security Incidents - Chunk 7 | data_security_policy.txt - Security Incidents - Chunk 7 | Correct |  |
| 10 | Answerable | What does AI readiness training cover? | responsible | Answer: AI readiness training covers practical use cases, data safety, and responsible adoption of artificial intelligence, helping teams identify safe and useful ways to adopt AI. [1][2] Source: services_and_pricing.txt - AI Readiness Training - Chunk 15, company_profile.pdf - Page 1 - Chunk 2 | services_and_pricing.txt - AI Readiness Training - Chunk 15; company_profile.pdf - Page 1 - Chunk 2 | Correct |  |
| 11 | Answerable | When is project kickoff scheduled after approval? | five business days | Answer: The project kickoff is scheduled within five business days after the customer approves the scope of work. [1] Source: services_and_pricing.txt - Project Delivery - Chunk 16 | services_and_pricing.txt - Project Delivery - Chunk 16 | Correct |  |
| 12 | Answerable | How often does the project team send progress updates? | once each week | Answer: The project team sends a progress update once each week. [1] Source: services_and_pricing.txt - Project Delivery - Chunk 16 | services_and_pricing.txt - Project Delivery - Chunk 16 | Correct |  |
| 13 | Answerable | Where should billing questions be sent? | billing@nexacore.example | Answer: Billing questions should be sent to billing@nexacore.example. [1] Source: services_and_pricing.txt - Project Delivery - Chunk 16 | services_and_pricing.txt - Project Delivery - Chunk 16 | Correct |  |
| 14 | Answerable | Who can access customer data? | authorised team members | Answer: Only authorised team members who need it for their work can access customer data. [1] Source: data_security_policy.txt - NexaCore Data Security Policy - Chunk 6 | data_security_policy.txt - NexaCore Data Security Policy - Chunk 6 | Correct |  |
| 15 | Answerable | Where should privacy questions be sent? | privacy@nexacore.example | Answer: Send privacy questions to privacy@nexacore.example. [1] Source: data_security_policy.txt - Data Requests - Chunk 9 | data_security_policy.txt - Data Requests - Chunk 9 | Correct |  |
| 16 | Unanswerable | What is the company CEO name? | I don't know | Answer: I don't know. Source: None | None | Correctly rejected |  |
| 17 | Unanswerable | What is the exact price of dashboard development? | I don't know | Answer: I don't know. Source: None | None | Correctly rejected |  |
| 18 | Unanswerable | Does NexaCore have an office in Mumbai? | I don't know | Answer: I don't know. Source: None | None | Correctly rejected |  |
| 19 | Unanswerable | What is the annual learning allowance amount? | I don't know | Answer: I don't know. Source: None | None | Correctly rejected |  |
| 20 | Unanswerable | Which programming language does NexaCore use? | I don't know | Answer: I don't know. Source: None | None | Correctly rejected |  |
