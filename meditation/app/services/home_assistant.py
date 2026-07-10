"""Safe server-side publisher for Home Assistant REST states and events."""

from __future__ import annotations

import asyncio
import os
from collections import deque
from typing import Any, Deque, Dict, List, Optional

import httpx

from .time_utils import parse_utc, utc_now, utc_string


EVENT_NAMES = {
    "started": "meditation_session_started",
    "paused": "meditation_session_paused",
    "resumed": "meditation_session_resumed",
    "completed": "meditation_session_completed",
    "stopped": "meditation_session_stopped",
}


class HomeAssistantPublisher:
    """Publish selected local state without ever passing credentials to clients."""

    def __init__(
        self,
        api_url: str,
        token: Optional[str] = None,
        transport: Optional[httpx.AsyncBaseTransport] = None,
    ):
        self.api_url = api_url.rstrip("/")
        self._token = token if token is not None else os.getenv("SUPERVISOR_TOKEN")
        self._transport = transport
        self.last_successful_update: Optional[str] = None
        self.last_full_entity_update: Optional[str] = None
        self.last_full_entity_attempt: Optional[str] = None
        self.latest_breathing_phase = "idle"
        self._last_session: Optional[Dict[str, Any]] = None
        self._errors: Deque[str] = deque(maxlen=10)

    @property
    def enabled(self) -> bool:
        return bool(self._token)

    @property
    def connection_state(self) -> str:
        if not self.enabled:
            return "disabled"
        return "connected" if self.last_successful_update else "unavailable"

    @property
    def recent_errors(self) -> List[str]:
        return list(self._errors)

    @staticmethod
    def _sensor(
        state: Any,
        name: str,
        unique_id: str,
        unit: Optional[str] = None,
        state_class: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        attrs: Dict[str, Any] = {
            "friendly_name": name,
            "unique_id": unique_id,
            "icon": "mdi:meditation",
        }
        if unit:
            attrs["unit_of_measurement"] = unit
        if state_class:
            attrs["state_class"] = state_class
        if attributes:
            attrs.update(attributes)
        return {"state": str(state), "attributes": attrs}

    def _states(
        self,
        current_session: Optional[Dict[str, Any]],
        last_session: Optional[Dict[str, Any]],
        stats: Dict[str, Any],
        current_phase: Optional[str] = None,
    ) -> Dict[str, Dict[str, Any]]:
        last_attributes: Dict[str, Any] = {}
        last_duration: Any = "unknown"
        last_name: Any = "unknown"
        if last_session is not None:
            last_attributes = {
                "session_uuid": last_session["session_uuid"],
                "meditation_name": last_session["meditation_name"],
                "start_time": last_session["started_at"],
                "end_time": last_session["ended_at"],
                "planned_duration_sec": last_session["planned_duration_sec"],
                "listened_duration_sec": last_session["listened_duration_sec"],
                "completion_percent": last_session["completion_percent"],
                "sound": last_session["sound_name"],
                "status": last_session["status"],
            }
            last_duration = round(last_session["listened_duration_sec"] / 60.0, 2)
            last_name = last_session["meditation_name"]
        active = current_session is not None
        if current_phase is not None:
            phase = current_phase
        elif active and self.latest_breathing_phase != "idle":
            phase = self.latest_breathing_phase
        elif active and not current_session["is_playing"]:
            phase = "paused"
        else:
            phase = "session" if active else "idle"
        return {
            "sensor.meditation_total_minutes_today": self._sensor(
                round(stats["listened_sec_today"] / 60.0, 2),
                "Meditation total minutes today",
                "meditation_total_minutes_today",
                "min",
                "total_increasing",
            ),
            "sensor.meditation_total_minutes_week": self._sensor(
                round(stats["listened_sec_this_week"] / 60.0, 2),
                "Meditation total minutes this week",
                "meditation_total_minutes_week",
                "min",
                "total_increasing",
            ),
            "sensor.meditation_sessions_today": self._sensor(
                stats["sessions_today"],
                "Meditation sessions today",
                "meditation_sessions_today",
                "sessions",
                "total_increasing",
            ),
            "sensor.meditation_sessions_week": self._sensor(
                stats["sessions_this_week"],
                "Meditation sessions this week",
                "meditation_sessions_week",
                "sessions",
                "total_increasing",
            ),
            "sensor.meditation_current_streak": self._sensor(
                stats["current_streak_days"],
                "Meditation current streak",
                "meditation_current_streak",
                "d",
                "measurement",
            ),
            "sensor.meditation_longest_streak": self._sensor(
                stats["longest_streak_days"],
                "Meditation longest streak",
                "meditation_longest_streak",
                "d",
            ),
            "sensor.meditation_last_session_duration": self._sensor(
                last_duration,
                "Meditation last session duration",
                "meditation_last_session_duration",
                "min",
                attributes=last_attributes,
            ),
            "sensor.meditation_last_session_name": self._sensor(
                last_name,
                "Meditation last session name",
                "meditation_last_session_name",
                attributes=last_attributes,
            ),
            "binary_sensor.meditation_session_active": {
                "state": "on" if active else "off",
                "attributes": {
                    "friendly_name": "Meditation session active",
                    "unique_id": "meditation_session_active",
                    "icon": "mdi:meditation",
                    "session_uuid": current_session["session_uuid"] if active else None,
                },
            },
            "sensor.meditation_current_phase": self._sensor(
                phase,
                "Meditation current phase",
                "meditation_current_phase",
            ),
        }

    async def _post_many(
        self,
        state_payloads: Dict[str, Dict[str, Any]],
        event_name: Optional[str],
        event_data: Dict[str, Any],
    ) -> bool:
        if not self._token:
            return False
        headers = {
            "Authorization": "Bearer " + self._token,
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(
                timeout=5.0,
                transport=self._transport,
                headers=headers,
            ) as client:
                requests = [
                    client.post(self.api_url + "/states/" + entity_id, json=payload)
                    for entity_id, payload in state_payloads.items()
                ]
                if event_name:
                    requests.append(
                        client.post(
                            self.api_url + "/events/" + event_name, json=event_data
                        )
                    )
                responses = await asyncio.gather(*requests)
                for response in responses:
                    response.raise_for_status()
            self.last_successful_update = utc_string(utc_now())
            return True
        except (httpx.HTTPError, OSError) as error:
            # The exception class is enough for diagnostics; URLs, headers,
            # bodies, and tokens are deliberately excluded.
            self._errors.append("home_assistant_publish_failed:" + type(error).__name__)
            return False

    async def publish_session(
        self,
        action: str,
        session: Dict[str, Any],
        stats: Dict[str, Any],
        entities_enabled: bool,
        fire_events: bool,
    ) -> bool:
        if not entities_enabled or not self.enabled:
            return False
        if session["status"] == "in_progress":
            current_session: Optional[Dict[str, Any]] = session
        else:
            current_session = None
            self._last_session = session
            self.latest_breathing_phase = "idle"
        event_name = EVENT_NAMES.get(action) if fire_events else None
        event_data = {
            "session_uuid": session["session_uuid"],
            "meditation": session["meditation_name"],
            "status": session["status"],
            "planned_duration_sec": session["planned_duration_sec"],
            "listened_duration_sec": session["listened_duration_sec"],
            "completion_percent": session["completion_percent"],
        }
        self.last_full_entity_attempt = utc_string(utc_now())
        published = await self._post_many(
            self._states(current_session, self._last_session, stats),
            event_name,
            event_data,
        )
        if published:
            self.last_full_entity_update = self.last_successful_update
        return published

    def full_update_due(self, interval_sec: int) -> bool:
        reference = self.last_full_entity_attempt or self.last_full_entity_update
        if not reference:
            return True
        elapsed = (utc_now() - parse_utc(reference)).total_seconds()
        return elapsed >= interval_sec

    async def publish_reconciliation(
        self,
        stats: Dict[str, Any],
        current_session: Optional[Dict[str, Any]],
        last_session: Optional[Dict[str, Any]],
        current_phase: str,
        entities_enabled: bool,
    ) -> bool:
        """Reconcile Recorder-visible states without emitting lifecycle events."""
        if not entities_enabled or not self.enabled:
            return False
        self._last_session = last_session
        self.latest_breathing_phase = current_phase if current_session else "idle"
        self.last_full_entity_attempt = utc_string(utc_now())
        published = await self._post_many(
            self._states(
                current_session,
                last_session,
                stats,
                self.latest_breathing_phase,
            ),
            None,
            {},
        )
        if published:
            self.last_full_entity_update = self.last_successful_update
        return published

    async def publish_breathing_phase(
        self,
        phase: str,
        session_uuid: Optional[str],
        entities_enabled: bool,
        fire_events: bool,
    ) -> bool:
        self.remember_breathing_phase(phase)
        if not entities_enabled or not self.enabled:
            return False
        states = {
            "sensor.meditation_current_phase": self._sensor(
                phase, "Meditation current phase", "meditation_current_phase"
            )
        }
        event_name = "meditation_breathing_phase_changed" if fire_events else None
        return await self._post_many(
            states,
            event_name,
            {"session_uuid": session_uuid, "phase": phase},
        )

    def remember_breathing_phase(self, phase: str) -> None:
        """Keep local phase truth even when an outbound phase write is coalesced."""
        self.latest_breathing_phase = phase
