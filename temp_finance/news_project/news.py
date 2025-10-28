#%%
import requests

search_term = "cancer AND phase 2"
base_url = "https://clinicaltrials.gov/api/query/full_studies"
params = {
    'expr': search_term,
    'min_rnk': 1,
    'max_rnk': 10,
    'fmt': 'json'
}

#%%
response = requests.get(base_url, params=params)
data = response.json()

trials = data['FullStudiesResponse']['FullStudies']
# %%
