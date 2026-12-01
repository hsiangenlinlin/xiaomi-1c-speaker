"""Configure a single LAN robot and an existing private key file on HA."""
from pathlib import Path
import voluptuous as vol
from homeassistant import config_entries
from .backend import connect, verify, validate_host

DOMAIN = 'xiaomi_1c_speaker'

class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input:
            try:
                user_input['host'] = validate_host(user_input['host'])
                if not Path(user_input['key_path']).is_absolute():
                    raise ValueError('Key path must be absolute')
                conn = await connect(user_input)
                try:
                    await verify(conn)
                    user_input['host_key'] = conn.get_server_host_key().export_public_key().decode().strip()
                finally:
                    conn.close()
                    await conn.wait_closed()
                await self.async_set_unique_id(user_input['host'])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title='Xiaomi 1C Speaker', data=user_input)
            except (OSError, ValueError):
                errors['base'] = 'cannot_connect'
            except Exception:
                errors['base'] = 'cannot_connect'
        return self.async_show_form(step_id='user', data_schema=vol.Schema({
            vol.Required('host'): str,
            vol.Required('key_path', default='/config/xiaomi_1c_speaker/robot.id_rsa'): str,
        }), errors=errors)
