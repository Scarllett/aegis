from langchain_ollama import OllamaLLM

llm = OllamaLLM(model="llama3")
cevap = llm.invoke("Siber güvenlikte DDoS nedir? Kısa ve teknik bir tanım yap.")
print(cevap)