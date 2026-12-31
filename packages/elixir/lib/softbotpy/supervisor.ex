defmodule SoftBotPy.Supervisor do
  use Supervisor

  @platforms [:telegram, :bale, :soroush, :rubika]

  def start_link(opts \\ []) do
    Supervisor.start_link(__MODULE__, opts, name: __MODULE__)
  end

  @impl true
  def init(_opts) do
    children = [
      {Registry, keys: :unique, name: SoftBotPy.WorkerRegistry},
      {Finch, name: SoftBotPy.HTTPPool, pools: %{default: [size: 64, count: 4]}},
      {SoftBotPy.RateLimiter, []},
      {DynamicSupervisor, strategy: :one_for_one, name: SoftBotPy.BotSupervisor}
    ]

    Supervisor.init(children, strategy: :one_for_one)
  end

  def supported_platforms, do: @platforms
end
