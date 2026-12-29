import httpx

from backend.providers.models import ModelError


class Supabase:
    """PostgREST runs as the signed-in user, never as a service role."""
    def __init__(self, settings, session):
        self.url = settings.supabase_url + "/rest/v1/"
        self.headers = {"apikey": settings.supabase_publishable_key.get_secret_value(),
                        "Authorization": "Bearer " + session.access}

    def _request(self, route, method="GET", params=None, body=None, prefer=""):
        try:
            with httpx.Client(timeout=12, trust_env=False) as client:
                result = client.request(method, self.url+route, params=params, json=body,
                                        headers={**self.headers, "Prefer":prefer})
            if result.status_code == 409:
                raise ModelError("revision_conflict",409)
            if result.status_code == 401:
                raise ModelError("sign_in_required",401)
            result.raise_for_status()
            return result.json() if result.content else None
        except (ValueError,httpx.HTTPError):
            raise ModelError("storage_unavailable",503) from None

    def summaries(self, offset):
        return self._request("wood_conversations",params={"select":"id,title,revision,updated_at",
                            "offset":offset,"limit":100,"order":"updated_at.desc,id"})

    def messages(self, cid, offset):
        return self._request("wood_messages", params={"conversation_id":"eq."+cid, "order":"seq",
            "select":"turn_id,question,answer,provider,label","offset":offset,"limit":100})

    def append(self, cid, expected, turns):
        return self._request("rpc/wood_append","POST",body={"p_id":cid,"p_expected":expected,"p_turns":turns})

    def delete(self, cid, revision):
        result = self._request("wood_conversations","DELETE",
            params={"id":"eq."+cid,"revision":f"eq.{revision}"},prefer="return=representation")
        if not result:
            raise ModelError("revision_conflict",409)

    def get_profile(self):
        rows = self._request("wood_settings",params={"select":"profile","limit":1})
        return rows[0]["profile"] if rows else None

    def save_profile(self, profile):
        self._request("wood_settings","POST",body={"profile":profile},prefer="resolution=merge-duplicates")

    def record(self, usage):
        self._request("wood_usage","POST",body=usage)

    def usage(self):
        return self._request("wood_usage",params={"order":"created_at.desc","limit":100,
            "select":"provider,model,status,elapsed_ms,input_tokens,output_tokens"})
