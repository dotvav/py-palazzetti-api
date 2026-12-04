"""Example usage script."""

import asyncio

from pypalazzetti.client import PalazzettiClient


async def main():
    client = PalazzettiClient("192.168.1.73")
    print(f"Connection: {await client.connect()}")
    print(f"Check if online: {await client.is_online()}")
    print(f"Update: {await client.update_telemetry()}")
    print(f"MAC address: {client.mac}")
    print(f"Name: {client.name}")
    print(f"Room temperature: {client.current_temperature}")
    print(f"Target temperature: {client.target_temperature}")
    print(f"Status: {client.status}")
    print(f"Set target temperature: {await client.set_target_temperature(22)}")
    print(f"Target temperature: {client.target_temperature}")
    print(f"Min fan speed: {client.min_fan_speed()}")
    print(f"Max fan speed: {client.max_fan_speed()}")
    print(f"Set fan speed: {await client.set_fan_auto()}")
    print(f"Fan speed: {client.current_fan_speed()}")
    print("---")
    for temp in client.list_temperatures():
        print(f"{temp.description_key}={getattr(client, temp.state_property)}")
    print("---")
    print(client.to_json(redact=True))


asyncio.new_event_loop().run_until_complete(main())
