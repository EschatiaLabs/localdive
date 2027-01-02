"""The omni engine: one realtime model hears the microphone, sees the screen, speaks and acts.

MiniCPM-o 5.5 is the first model it runs. Its server takes one second of raw 16 kHz audio and one
screen frame per unit and answers with its own speech, text and tool calls, so no local speech
to text and no local text to speech run in this engine. See docs/omni.md.
"""
