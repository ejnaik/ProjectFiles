# Interview walkthrough

**30-second explanation:** I built a telecom retention engine that scores customer churn risk with XGBoost and prioritizes the highest-risk 20%, matching a limited outreach budget. I serve individual TreeSHAP explanations through FastAPI and use LangChain to route high- and medium-risk customers through policy retrieval, human-review guardrails, and optional LLM drafting. I evaluated two models on the same holdout; the synthetic-support experiment didn't show improvement, so I recommend the tabular baseline until actual support logs can be tested.

## Common questions
- **Why XGBoost?** Strong nonlinear interactions on mixed tabular features, fast training, efficient serving, and exact TreeSHAP for trees.
- **Why not accuracy?** Limited outreach capacity and class imbalance; top-K capture and precision reflect resources better than a generic accuracy threshold.
- **Why an LLM?** Support notes are semi-structured natural language. A structured extractor can recognize sentiment and distinct issues even when not explicitly encoded as table columns. The LLM also drafts evidence-based explanations from retrieved policy documents. Numeric prediction, eligibility and offer authority remain deterministic.
- **Why LangChain instead of a single prompt?** LCEL composes ordinary Python routing, FAISS retrieval, optional prompt/model/parsing steps and deterministic policy validation. Each function is independently testable.
- **What is RAG?** Index policy text, retrieve relevant eligible passages for a customer's risk and issues, supply those to a generator. Grounded retrieval does not guarantee correct actions; validate against source policies.
- **What is the improvement?** Baseline held-out recall 63.09%; augmented simulation 63.03%. No credible improvement shown. Real data and an LLM ablation are needed. Don't invent an uplift.
- **How do you show time saving?** Run a controlled analyst workflow study, measure elapsed handling time and policy compliance. Machine workflow latency alone is not a manual saving.
- **Do SHAP features cause churn?** No. They explain model behavior on this input.
- **Do you execute the offer?** No. The playbook produces recommendations only; actual eligibility must be verified and any outreach approved.
