import json
import os

import requests
from langchain.tools import tool

class SearchTools():
    @tool("Search the internet")
    def search_internet(query):
        print("Searching the internet...")
        top_result_to_return = 5
        url = "https://google.serper.dev/search"
        # news 탭에 대해 찾음
        payload = json.dumps({"q": query, "num": top_result_to_return, "tbm": "nws"})
        headers = {
            'X-API-KEY': os.environ['SERPER_API_KEY'],
            'content-type': 'application/json'
        }

        response = requests.request("POST", url, headers=headers, data=payload)
        # 에러가 있는지 확인
        if 'organic' not in response.json():
            return "Sorry, I couldn't find anything about that, there could be an error with you serper api key."
        else:
            results = response.json()['organic']
            # 최종 결과를 string으로 해서 리턴하게 한다
            string = []
            print("Results:", results[:top_result_to_return])
            for result in results[:top_result_to_return]:
                try:
                    date = result.get('date', 'Date not available')
                    string.append('\n'.join([
                        f"Title: {result['title']}",
                        f"Link: {result['link']}",
                        f"Date: {date}",
                        f"Snippet: {result['snippet']}",
                        "\n-----------------"
                    ]))
                except KeyError:
                    continue
            
            return '\n'.join(string)