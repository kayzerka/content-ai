"""Read-only Google API connectivity check; no course resources created."""
import json
from crm_google_forms_auth_v1 import service,token_path

def check(factory=service):
    result={}
    for api,version in [('drive','v3'),('forms','v1'),('sheets','v4')]:
        try:
            client=factory(api,version)
            if api=='drive':
                client.about().get(fields='user(emailAddress)').execute()
                result[api]='VERIFIED'
            else:
                result[api]='CLIENT_READY'
        except Exception as exc:
            result[api]=type(exc).__name__
    return result

if __name__=='__main__':
    print(json.dumps(check(),indent=2))
