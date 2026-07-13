import datetime
import logging
import os

import guava
from guava import logging_utils

import weather

agent = guava.Agent(
    name="Grace",
    purpose="You are a helpful voice agent.",
    organization="Weather Wizards",
)

logger = logging.getLogger(__name__)


def collect_weather_request(call: guava.Call, introduce: bool):
    checklist = []
    if introduce:
        checklist.append(
            "Introduce yourself and explain that you can provide a weather "
            "forecast for any location and time."
        )
    last_location = call.get_variable("last_location")
    if last_location:
        location_description = (
            f"The location the caller wants the forecast for. The caller "
            f"previously asked about {last_location} — only collect this if "
            "they want a different location, otherwise skip it."
        )
    else:
        location_description = "The location the caller wants the forecast for"
    checklist += [
        guava.Field(
            key="location",
            field_type="multiple_choice",
            searchable=True,
            required=not last_location,
            description=location_description,
        ),
        # guava's "datetime" field type raises NotImplementedError, so
        # collect the date and hour separately and combine them later.
        guava.Field(
            key="date",
            field_type="date",
            description="The date the caller wants the forecast for",
        ),
        guava.Field(
            key="hour",
            field_type="integer",
            description=(
                "The hour of day the caller wants the forecast for, "
                "in 24-hour format (0-23). Convert times like 3 PM to 15."
            ),
        ),
    ]
    call.set_task(
        "weather_request",
        objective="You are Grace, a voice agent for Weather Wizards. Help callers get a weather forecast.",
        checklist=checklist,
    )


@agent.on_call_start
def on_call_start(call: guava.Call):
    collect_weather_request(call, introduce=True)


def location_queries(query: str):
    # The agent sends natural-language queries ("Long Beach California",
    # "New York, New York, United States"), but the geocoder only matches
    # bare place names — retry with progressively shorter prefixes.
    yield query
    head = query.split(",")[0].strip()
    words = head.split()
    for n in range(len(words), 0, -1):
        candidate = " ".join(words[:n])
        if candidate != query and len(candidate) >= 2:
            yield candidate


@agent.on_search_query("location")
def search_location(call: guava.Call, query: str):
    # Cache label -> coordinates across searches so on_weather_request_done
    # can resolve whichever choice the caller ends up picking.
    choices = call.get_variable("location_choices") or {}
    # On repeat requests the agent re-searches a previously chosen label
    # verbatim, which the geocoder can't match — resolve known labels directly.
    if query in choices:
        return [query], []
    places = []
    for candidate in location_queries(query):
        places = weather.search_locations(candidate)
        if places:
            break
    matches = []
    for place in places:
        label = weather.describe_location(place)
        choices[label] = {
            "name": place["name"],
            "latitude": place["latitude"],
            "longitude": place["longitude"],
        }
        if label not in matches:
            matches.append(label)
    call.set_variable("location_choices", choices)
    return matches, []


@agent.on_task_complete("weather_request")
def on_weather_request_done(call: guava.Call):
    # On repeat requests the location field is optional; fall back to the
    # previous location if the caller didn't pick a new one.
    location = call.get_field("location") or call.get_variable("last_location")
    place = call.get_variable("location_choices")[location]
    call.set_variable("last_location", location)
    date = call.get_field("date")
    time = datetime.datetime(
        date["year"], date["month"], date["day"], int(call.get_field("hour"))
    )
    logger.info("Forecast requested for %s at %s", location, time)
    try:
        forecast = weather.get_forecast(place, time)
    except Exception:
        logger.exception("Failed to fetch forecast for %s at %s", location, time)
        call.hangup(
            "Apologize that you couldn't get the forecast right now, "
            "and thank the caller for calling Weather Wizards."
        )
        return
    call.set_task(
        "follow_up",
        objective="Give the caller their forecast, then see if they need anything else.",
        checklist=[
            f"Tell the caller the forecast: {forecast}",
            guava.Field(
                key="another_forecast",
                field_type="multiple_choice",
                choices=["yes", "no"],
                description=(
                    "Ask if there is anything else you can help with, "
                    "such as another forecast"
                ),
            ),
        ],
    )


@agent.on_task_complete("follow_up")
def on_follow_up_done(call: guava.Call):
    if call.get_field("another_forecast") == "yes":
        collect_weather_request(call, introduce=False)
    else:
        call.hangup("Thank the caller for calling Weather Wizards and say goodbye.")


if __name__ == "__main__":
    logging_utils.configure_logging()
    agent.listen_phone(os.environ["GUAVA_AGENT_NUMBER"])
