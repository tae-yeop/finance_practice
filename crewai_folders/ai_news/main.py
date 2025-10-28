from crewai import Crew, Process
from langchain_openai import ChatOpenAI
from agents import AINewsLetterAgent
from tasks import AINewsletterTasks
from file_io import save_markdown

from dotenv import load_dotenv
load_dotenv()

agents = AINewsLetterAgent()
tasks = AINewsletterTasks()


openaigpt4 = ChatOpenAI(
    model="gpt-4"
)

editor = agents.editor_agent()
news_fetcher = agents.news_fetcher_agent()
news_analyzer = agents.news_analyzer_agent()
newsletter_compiler = agents.newsletter_compiler_agent()

# Setting up tasks
fetch_news_task = tasks.fetch_news_task(news_fetcher)
# 다중 task를 넣을 수 있다
analyzed_news_task = tasks.analyze_news_task(news_analyzer, [fetch_news_task])
compiled_newsletter_task = tasks.compile_newsletter_task(
    newsletter_compiler, [analyzed_news_task], callback_function=save_markdown
)
# 


crew = Crew(
    agents=[editor, news_fetcher, news_analyzer, newsletter_compiler],
    tasks=[fetch_news_task, analyzed_news_task, compiled_newsletter_task],
    process=Process.hierarchical,
    manager_llm=openaigpt4, # hierachical process에서 사용될 llm
    verbose=2
)

results = crew.kickoff()

print("Crew Work results")
print(results)