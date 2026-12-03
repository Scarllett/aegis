from fastapi import FastAPI
from pydantic import BaseModel
import chromadb
import ollama

app = FastAPI(title="AEGIS Backend API")

# ChromaDB bağlantısı
chroma_client = chromadb.PersistentClient(path="./chroma_db")
collection = chroma_client.get_collection(name="aegis_tehditler")

# Yusuf'un simülatöründen gelen GÜNCEL veri formatı
class ThreatAlert(BaseModel):
    features: dict
    prediction: str
    confidence: float
    actual_label: str

@app.post("/api/alert")
def receive_alert(alert: ThreatAlert):
    print(f"\n[!] YENİ ALARM: {alert.prediction} (Gerçek Etiket: {alert.actual_label})")

    # 1. RAG: Tehdit veritabanından saldırı türüne (prediction) göre çözüm ara
    eslesenler = collection.query(
        query_texts=[alert.prediction],
        n_results=1
    )
    
    rag_bilgisi = "Veritabanında bu saldırıya özel bilgi bulunamadı."
    if eslesenler['documents'] and eslesenler['documents'][0]:
        rag_bilgisi = eslesenler['documents'][0][0]

    # 2. LLM: Llama 3'e verileri ve RAG içeriğini verip rapor yazdır
    prompt = f"""
    Sen kıdemli bir siber güvenlik analistisin. Aşağıdaki ağ anomalisini incele ve Türkçe kısa bir müdahale raporu yaz.
    
    Tespit Edilen Saldırı: {alert.prediction}
    Güven Skoru: {alert.confidence}
    Protokol Tipi: {alert.features.get('protocol_type', 'Bilinmiyor')}
    
    Referans Çözüm Önerisi (RAG): {rag_bilgisi}
    
    Lütfen durumu özetle ve sistem yöneticisi için acil aksiyon adımlarını listele.
    """
    
    print("[*] Llama 3 RAG verisiyle analiz yapıyor, lütfen bekleyin...")
    
    response = ollama.chat(model='llama3', messages=[
        {'role': 'user', 'content': prompt}
    ])
    
    analiz_raporu = response['message']['content']
    print("[+] Analiz Tamamlandı!\n")
    print(analiz_raporu)
    print("-" * 50)
    
    return {
        "status": "success",
        "llm_analysis": analiz_raporu
    }