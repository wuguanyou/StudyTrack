from types import SimpleNamespace
from admin_history import can_view_history


def test_explicit_local_admin_grant_and_revocation():
    app=SimpleNamespace(config={'ADMIN_ACCOUNT_IDS':'7','ADMIN_GOOGLE_SUBS':''})
    assert can_view_history(app,{'AccountID':7,'GoogleSub':None})
    assert not can_view_history(app,{'AccountID':8,'GoogleSub':None})
    assert not can_view_history(app,None)
    app.config['ADMIN_ACCOUNT_IDS']=''
    assert not can_view_history(app,{'AccountID':7,'GoogleSub':None})


def test_google_admin_stays_supported_without_email_matching():
    app=SimpleNamespace(config={'ADMIN_GOOGLE_SUBS':'verified-sub','ADMIN_ACCOUNT_IDS':''})
    assert can_view_history(app,{'AccountID':8,'GoogleSub':'verified-sub'})
    assert not can_view_history(app,{'AccountID':8,'Email':'owner@example.test','GoogleSub':None})
