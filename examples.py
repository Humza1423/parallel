"""Original fictional *source histories* only. All continuations use the local model."""

import time

SOURCES = {
    "Maya": """
>ok the photos came out
>you'll never guess which one i'm framing
<please not the one with the pigeon
>me and that pigeon have a bond now
<it stole your croissant maya
>exactly. we have history
|
<how was your first day at the studio?
>surprisingly good??
>except i made coffee and forgot to put a mug under it
<ah the house special
<one flat white for the floor
>😭
|
>hey are we still doing sunday
<yeah i'm free after 2
<wanna try the market by the station?
>yes yes just one thing
>no more vintage cameras for me
<no promises
|
<developed that last roll from sunday
>wait show me
>did the one in the rain turn out?
<barely but i kinda love it
>ok send it when you're home
|
>i've been staring at the rain photo for like ten minutes
<worth getting soaked for then?
>absolutely
>so when are we taking the next one?
""",
    "Tess": """
<you in the queue?
>behind the guy with the giant purple hat
>impossible to miss lol
<found him
<oh there's two of them
>of course there are 💀
|
>that opener was ridiculous
<the bass is still rattling around my head
>already looking for tickets to the next one
<send em my way
|
<made you a playlist for the train
>no way you put that song first
>i'm giggling on public transport
<my work here is done
|
>quiet night tonight or are we going outside
<quiet one i think
>good call. i'm in bed already lol
|
<just saw the lineup for friday
>oh???
>tell me it's who i think it is
""",
    "Nina": """
>I'm heading to the library. Need anything?
<maybe a reason to finish this essay
>Can't help there. Banana bread?
<that'll do nicely
|
<how's your presentation looking?
>Done. I'm closing the laptop and walking to the lake.
<good idea actually
>You're welcome to join.
|
>Thanks for listening yesterday.
<i'm glad you told me
>It helped to say it out loud.
|
<feel like we've both been flat out lately
>Yeah. I miss our walks.
<me too
|
>I've got a completely free Saturday for once.
>Want to do something together?
""",
}


def examples():
    for n, (name, source) in enumerate(SOURCES.items()):
        messages = []
        ts = int(time.time() * 1000) - (16 + n) * 86400000
        for line in source.strip().splitlines():
            if line == "|":
                ts += 4 * 86400000
                continue
            ts += 42000
            messages.append(
                dict(
                    id=f"{name}-{len(messages)}",
                    speaker="self" if line[0] == "<" else "partner",
                    timestamp=ts,
                    text=line[1:],
                )
            )
        yield dict(
            id=name.lower(),
            name=name,
            portrait=name.lower() + ".jpg",
            fictional=True,
            messages=messages,
            trainingConsent=False,
            corrections={},
            revision=1,
        )
