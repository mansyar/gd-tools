extends RefCounted
class_name DoublerEdgeSubject

## Collaborator for the Doubler edge cases added in phase 2.
##
## It exercises required constructor arguments, a void coroutine, typed
## collection and Signal returns, and mutable call arguments so the suite can
## prove that a double captures arguments at call time rather than by
## reference.

signal completed

var events: Array[String] = []
var initial: int = 0
var label: String = ""


func _init(required: int = 0, tag: String = "") -> void:
	initial = required
	label = tag


func ping(value: int = 1) -> int:
	events.append("ping")
	return value


func take_payload(payload: Array) -> void:
	events.append("payload")


func async_note(text: String) -> void:
	var tree := Engine.get_main_loop() as SceneTree
	await tree.create_timer(0.01).timeout
	events.append(text)


func signal_value() -> Signal:
	return Signal()


func typed_numbers() -> Array[int]:
	return [1, 2]


func mapping() -> Dictionary:
	return {}


func typed_mapping() -> Dictionary[String, int]:
	return {}


class Inner:
	func describe(x: int = 3) -> String:
		return "inner-%d" % x
