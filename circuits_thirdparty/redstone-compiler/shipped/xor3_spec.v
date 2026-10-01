// s of Redstone-Compiler's buffered_half_adder_graph (src/graph/logic.rs): three-input XOR
module xor3(input a, input b, input cin, output s);
  assign s = a ^ b ^ cin;
endmodule
