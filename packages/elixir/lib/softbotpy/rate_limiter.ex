defmodule SoftBotPy.RateLimiter do
  use GenServer

  @table :softbotpy_buckets

  def start_link(opts) do
    GenServer.start_link(__MODULE__, opts, name: __MODULE__)
  end

  @impl true
  def init(_opts) do
    :ets.new(@table, [:named_table, :public, :set, write_concurrency: true, read_concurrency: true])
    {:ok, %{}}
  end

  # Lock-free read/update check per platform key
  def allow?(platform, rps \\ 30, burst \\ 30) do
    now = System.monotonic_time(:millisecond)

    case :ets.lookup(@table, platform) do
      [{^platform, tokens, last_ms}] ->
        refilled = min(burst, tokens + (now - last_ms) * rps / 1000.0)

        if refilled >= 1.0 do
          :ets.insert(@table, {platform, refilled - 1.0, now})
          true
        else
          false
        end

      [] ->
        :ets.insert(@table, {platform, burst - 1.0, now})
        true
    end
  end
end
