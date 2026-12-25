"""Google Forms OAuth adapter. Explicit local authorization; no network on import."""
import os
from pathlib import Path

SCOPES=('https://www.googleapis.com/auth/forms.body',
        'https://www.googleapis.com/auth/forms.responses.readonly',
        'https://www.googleapis.com/auth/drive.file',
        'https://www.googleapis.com/auth/userinfo.email',
        'openid')
OWNER='dariapoberezhna88@gmail.com'

def token_path():
    return Path(os.environ.get('CRM_FORMS_TOKEN_PATH',str(Path.home()/'.config/content-ai/forms-token.json'))).expanduser()

def verify_owner(credentials):
    from googleapiclient.discovery import build
    info=build('oauth2','v2',credentials=credentials,cache_discovery=False).userinfo().get().execute()
    if info.get('email','').casefold()!=OWNER.casefold() or info.get('verified_email') is not True:
        raise PermissionError('Google Forms owner mismatch')

def save(credentials):
    path=token_path()
    path.parent.mkdir(parents=True,exist_ok=True)
    import tempfile
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'w') as stream: stream.write(credentials.to_json())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def authorize():
    from google_auth_oauthlib.flow import InstalledAppFlow
    flow=InstalledAppFlow.from_client_secrets_file(os.environ['CRM_FORMS_CLIENT_SECRET_PATH'],SCOPES)
    credentials=flow.run_local_server(port=0,login_hint=OWNER,prompt='consent',access_type='offline')
    verify_owner(credentials)
    if not credentials.refresh_token: raise PermissionError('offline access required')
    save(credentials)

def service(api='forms',version='v1'):
    if os.getenv('CRM_GOOGLE_FORMS_ENABLED')!='1': raise PermissionError('Google Forms disabled')
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    credentials=Credentials.from_authorized_user_file(str(token_path()),SCOPES)
    if not credentials.valid:
        credentials.refresh(Request())
        verify_owner(credentials)
        save(credentials)
    else:
        verify_owner(credentials)
    return build(api,version,credentials=credentials,cache_discovery=False)

if __name__=='__main__':
    authorize()
