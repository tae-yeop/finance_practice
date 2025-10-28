from transformers import BertTokenizer, BertModel
import torch
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

tokenizer = BertTokenizer.from_pretrained('bert-base-uncased', cache_dir='/home/tyk/tmp')
model = BertModel.from_pretrained('bert-base-uncased', cache_dir='/home/tyk/tmp')

labels = ["Technology", "Finance", "Science", "Politics", "Sports"]
label_descriptions = [
    "Articles related to technology and gadgets",
    "Articles related to financial markets and economy",
    "Articles about scientific discoveries and research",
    "Articles about political events and government policies",
    "Articles related to sports events and teams"
]

def encode_text(text):
    inputs = tokenizer(text, return_tensors='pt', truncation=True, padding=True, max_length=512)
    print(inputs.keys())
    with torch.no_grad():
        outputs = model(**inputs)

    print(outputs.keys())
    return outputs.last_hidden_state[:, 0, :].numpy()

labels = ["Technology", "Finance", "Science", "Politics", "Sports"]
label_descriptions = [
    "Articles about the latest technology, gadgets, software, and hardware.",
    "Articles discussing the financial market, economic trends, and investment.",
    "Articles covering scientific research, discoveries, and academic studies.",
    "Articles about political news, government policies, and international relations.",
    "Articles on sports events, teams, athletes, and competitions."
]

# 각 라벨 설명을 BERT 임베딩으로 변환
label_embeddings = np.vstack([encode_text(label) for label in label_descriptions])

# 새로운 기사 분류 함수
def classify_article(article):
    article_embedding = encode_text(article)
    similarities = cosine_similarity(article_embedding, label_embeddings)
    best_match_idx = np.argmax(similarities)
    return labels[best_match_idx]

# 테스트 기사 분류
test_article = "Tesla announces new electric car model"
print(f"The article is classified under the sector: {classify_article(test_article)}")